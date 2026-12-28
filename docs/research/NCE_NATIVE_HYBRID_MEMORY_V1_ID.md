# NCE Native Hybrid Memory Notes v1

Status: experimental implementation note for the experiment/drawing-v1 branch.

## Changes in this revision

- NBM1 BWT/MTF no longer allocates its counting-sort workspace at the full input length immediately. It starts with 256 counters and grows only when the active suffix-class count requires more.
- NCB1 now assembles the intermediate NWD1 representation in one writable bytearray. The ctypes bridge exposes that buffer directly to the native BWT/MTF transform instead of copying the complete buffer into another ctypes-owned array.
- NCB1 drops references to the large intermediate and transformed buffers as soon as each stage no longer needs them.

## Memory and garbage-collection policy

Python cyclic GC is left enabled with the interpreter's normal policy. An unconditional gc.collect() after every chunk is not used: immutable byte buffers are normally reclaimed by reference counting as soon as their last reference is dropped, while native C allocations must be released by the C codec's matching free function. Explicit collection cannot reclaim a live buffer or repair a native allocation leak.

The practical controls are bounded chunk sizes and in-flight work, prompt release of candidate/intermediate buffers, and correct native free paths. This revision addresses buffer duplication and one oversized native workspace; it does not claim that the full worker's peak memory has been optimized yet.

## Compatibility and correctness

The NCB1 container structure and NBM1 bytes on disk are unchanged. The transform is lossless and its decoder remains byte-exact. New unit tests cover the bytearray view, native round-trip, and NCB1 writable intermediate.

## Limits

The counter array can still grow up to the number of active suffix classes. The four suffix/class arrays remain O(n), and LZHF's working arrays are not changed here. The memory reduction therefore depends on the input's class progression and should be measured on representative corpora before claiming a fixed percentage improvement.


## 5. Candidate worker memory lifecycle

The engine's chunk worker now evaluates one candidate at a time rather than storing a list containing every compressed payload. LZSS and LZHF establish the baseline; NWD1 and BMTF compare against the same Huffman baseline; NCB1 is evaluated after the direct BMTF/NWD candidates. A candidate replaces the current best only when strictly smaller, preserving the previous tie priority.

The worker releases losing candidate payloads immediately and drops the direct Huffman buffer after the candidates that need it have been evaluated. Python's normal cyclic GC remains enabled; no full collection is forced per chunk because that would add work without reclaiming live buffers. The integration is tested through NCE's package engine loader and the worker remains a top-level, pickleable function for process workers.


## 6. LZHF workspace scaling

The native LZHF compressor now sizes its hash-head table from the chunk length: approximately two buckets per input byte, rounded to a power of two and capped at the existing 2^20 table size. This avoids allocating the full 4 MiB table for small chunks. Match offsets are already limited to 65,535 by the search loop, so the per-token distance workspace now stores 16-bit values instead of 32-bit values. The bitstream and decoder format are unchanged.

Approximate reduction for these two LZHF workspaces only (excluding the symbol array, predecessor array, other codec buffers, allocator overhead and concurrency):

| Chunk | Old hash + distance arrays | New hash + distance arrays | Approx. reduction |
|---:|---:|---:|---:|
| 64 KiB | 4.25 MiB | 0.625 MiB | 3.625 MiB |
| 256 KiB | 5 MiB | 2.5 MiB | 2.5 MiB |
| 1 MiB | 8 MiB | 6 MiB | 2 MiB |
| 4 MiB | 20 MiB | 12 MiB | 8 MiB |

These figures are allocation-size arithmetic, not measured process RSS. Unit tests cover empty/short inputs, repeated text, deterministic high-entropy input, and a 65,535-byte match-distance boundary. The full worker benchmark remains the authority for observed peak RSS and archive-size preservation.


## 7. Corpus-based hybrid winner sweep

The new benchmark suite packs seven deterministic corpus types through the actual NCEWriter worker: repeated prose, structured JSONL, CSV, generated Python source, logs, multilingual UTF-8, and deterministic random bytes. Each corpus runs in a fresh process and records the selected codec ID/name, selected payload size, final NCE archive size, encode/decode time, SHA-256, exact round-trip, archive verification, and process peak RSS. This is intended to expose which native path actually wins on each data shape; it does not assume NCB1 should win every corpus.


## 8. Experimental LZHF match-search depth profiles

The production LZHF encoder currently compiles with match-chain depth 128. The C implementation exposes NCE_CHAIN_DEPTH as a compile-time parameter, so the experiment adds isolated profiles at 64, 128, 256, 512 and 1024 without changing the production wrapper, NCE chunk IDs or NHL1 bitstream.

Depth affects only how many hash-chain candidates the encoder explores when looking for a longer match. A deeper search can improve compression at additional CPU cost; it may also make no difference on data that has no useful matches. Decoding is independent of the search depth because the encoded NHL1 representation is unchanged.

The benchmark injects each tuned codec into the complete native hybrid chunk worker, so NWD1, BMTF and NCB1 are tested with the same LZHF profile rather than testing only the standalone Huffman codec. Results record the selected codec, payload size, encode/decode time, peak process RSS and exact SHA-256 round-trip per corpus/depth.

Run:

    python -B -m unittest tests.unit.test_lzhf_search_v14 -v
    python -B benchmarks/suites/benchmark_hybrid_lzhf_search_v1.py --size 262144 --depths 64,128,256,512,1024

No new depth becomes the production default unless a repeatable reduction in complete hybrid payload size is demonstrated on broader inputs without an unacceptable encode-time or memory penalty. The default 128 profile remains unchanged until then.

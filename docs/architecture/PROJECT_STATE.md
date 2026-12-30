# NCE Project State — Stable Candidate

**Checked:** 30 December 2026  
**Current work branch:** `candidate/stable-next`  
**Status:** candidate under validation; not a public release.

## Track references

- **Stable:** `main` at `003a6dc0ac73170002cbb89faf39d832b9b51cd1`. Public reference; not modified by candidate work.
- **Experimental:** `experiment/drawing-v1`. Contains the broader research programme.
- **Candidate:** `candidate/stable-next`. Created from the Stable SHA above; only selected patches are carried forward.

See [NCE_VERSION_TRACKS_ID.md](NCE_VERSION_TRACKS_ID.md).

## Selected patch: BMTF v14 scratch reuse

BMTF v14 reuses one full-size rank workspace in the BWT suffix-ranking stage. It preserves the NBM1 prefix and transformed bytes from v13. Archive codec IDs remain 0–5. Candidate encoder uses v14 while decoder remains v13.

### Prior experimental evidence

Linux x86-64, Python 3.11.18; seven deterministic diagnostic corpora; target chunks 256 KiB, 1 MiB, 4 MiB; two A/B repetitions:

- 84/84 isolated process exact round-trips.
- 42/42 pairs match payload length, payload SHA-256, and codec ID.
- Median process peak-RSS savings: 0.89 MiB (256 KiB), 3.95 MiB (1 MiB), 16.05 MiB (4 MiB).
- `ru_maxrss` is process-wide and includes runtime/allocator effects; it is not direct per-buffer allocation measurement.
- Diagnostic fixtures are not a universal real-file guarantee.

Snapshot: [BMTF v14 multi-size A/B](../../benchmarks/results/nce_bmtf_memory_v14_multisize_repeat2_20261230.json).

## Candidate validation result

- CI run [52738295435](https://github.com/FaizunN0/NCE/actions/runs/52738295435) passed on Python 3.10, 3.11, 3.12, and 3.13.
- Full unit/integration suite and both entry points passed.
- BMTF+LZHF and NCB1 archive integration exact round-trip and verify passed.
- Full-archive A/B at 1 MiB: 14/14 exact round-trip and verify; 7/7 pairs have identical payload SHA-256, codec ID and complete archive size.
- Peak RSS decreased for six diagnostic corpora; random data was 56 KiB higher. This variation is recorded rather than hidden.
- Existing archive fixture compatibility and corruption tests are included in the successful suite.

The BMTF v14 patch has passed the engineering gates for the Candidate. What remains is a **release decision**: whether to promote this selected patch from Candidate to the public Stable branch. HP testing is still deferred until it is on Stable. No Android/ARM testing was run.

## Research excluded from this Candidate

- **NHL2 compact Huffman header:** promising transform-level savings, but legacy v13 decoder cannot read it. It needs explicit codec/archive versioning and remains Experimental.
- **Drawing/DPT1:** diagnostic exact round-trips are promising, but it is not integrated into the archive writer.
- **LZSS v15:** improves standalone LZSS payload on synthetic fixtures but did not reduce the measured complete hybrid archive.

## Non-negotiable constraints

1. No PIP or third-party Python runtime dependencies.
2. Exact lossless reconstruction; compare SHA-256.
3. Preserve archive IDs, object identity, random access, and old reader compatibility.
4. Do not reuse codec IDs 0–5 for incompatible payloads.
5. Measure garbage collection and temporary-buffer management; do not force full collections per chunk without evidence.
6. Publish reproducible ratio, time, RAM and stability measurements with workload/platform boundaries.

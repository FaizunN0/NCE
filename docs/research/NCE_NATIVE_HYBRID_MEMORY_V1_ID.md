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

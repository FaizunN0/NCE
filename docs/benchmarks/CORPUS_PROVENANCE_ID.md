# Benchmark Corpus Provenance

The included historical JSON records describe assistant-authored synthetic fixtures designed to test repeated phrases, JSONL-like structures, Markdown and edge cases. They are not representative guarantees for arbitrary user data.

For new reports, record the source bytes, SHA-256, file size, corpus origin/license, NCE commit, Python version, OS/architecture, compiler and exact profile. Keep corpora with restricted or personal data out of public repositories.

Report archive size (including overhead), encode/decode time, peak RSS, verification result and output SHA-256. Compare the exact same input bytes between implementations.

## v1.2 reader compatibility fixture

The CI fixture `compat/v12/NCE_V12_Compat_Codec2_4KiB.nce` is a compact, deterministic compatibility probe: one 4 KiB object, NCE4 minor version 0.7, codec ID 2, and a fixed object ID. It exercises the older container-version reader path and legacy LZHF decoding. It is **not** a byte-for-byte copy of the historical 5 MiB release archive; the original larger archive is retained in the development source package, but is not mirrored into this repository.

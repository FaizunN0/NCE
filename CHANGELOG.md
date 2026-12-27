# NCE Changelog

## 1.4.3-alpha — Editions and project documentation
- Added Low-Memory, Balanced, Maximum-Ratio, and Swarm Experimental portable editions. All editions share the same archive format and codec implementations; only the default profile differs.
- Added edition metadata and packaging workflow.
- Fixed a concurrent native shared-library build race using unique temporary paths and atomic replacement; added a regression test.
- No new codec ID or archive-format change.

## 1.4.2-alpha — Native NWD1 decoder
- Added native C11 NWD1 expansion decoder in the NCB1 path, retaining the Python reference fallback.
- Measured 3.43×–3.53× verify+extract speedup on one synthetic 5 MiB JSONL archive in the reported Linux x86-64 test.

## 1.4.1-alpha — Native LZSS
- Added native C11 LZSS encoder/decoder with byte-identical bitstream compatibility against the Python reference on tested fixtures.
- Measured 2.44×–2.78× full-pack speedup on three synthetic 5 MiB text corpora in the reported test environment. No ratio improvement is claimed.

## 1.4.0-alpha — TUI
- Added a line-oriented terminal menu and unified launcher.
- Added archive creation, browsing, verification, extraction, updates, and diagnostics.

## 1.3.0-alpha — Indexed archive baseline
- Added chunk-indexed .nce archive, object identity, checksums, codec IDs 0–5, candidate selection, and raw fallback.

All speed and compression results depend on workload and platform. Synthetic benchmark results are not universal guarantees. Android/ARM/Termux, Windows, and macOS remain unvalidated in this development line.

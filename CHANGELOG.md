# NCE Changelog

This file summarizes user-visible changes. Detailed release notes are in [release patch notes](docs/releases/patch-notes/).

## Unreleased — research updates (2026-12-28)

- Added the experimental DPT1 columnar residual layout (wire v2), while preserving wire v1 decoding.
- Added invariant slot folding: repeated byte-identical fields are stored once in template literals rather than repeated residuals.
- Expanded the Drawing Pattern CI benchmark to 42 cases (seven corpora × three profiles × two layouts); all exact round-trips pass across the four-Python CI matrix.
- Added optional categorical-word slots as DPT1 wire v3/v4; default remains OFF and wire v1/v2 behavior is preserved.
- Added an 84-case OFF/ON A/B benchmark and stored its full JSON output at `benchmarks/results/drawing_pattern_categorical_word_ab_20261228.json`.
- The categorical-word option improves CSV candidates but worsens aggregate size in five of six profile/layout groups; it remains experimental and is not enabled by default.
- Drawing remains experimental and is not connected to the standard NCE archive writer.
- No archive-format, codec-ID, stable writer, or stable reader change.

## 1.4.3-alpha.1 — Source layout and reproducible packaging
- Organized implementation under `nce/`, native C sources under `native/c/`, and split tests/benchmarks/docs by purpose.
- Added backwards-compatible root import shims and public imports from `nce`.
- Added `python -m nce` as an additional launcher.
- Made ZIP package output deterministic and added regression coverage.
- Revalidated all four editions with create, verify, and SHA-256 round-trip tests. No archive-format or codec-ID change.

## 1.4.3-alpha — Edition packaging and project docs
- Fixed a multi-process native shared-library build race by using unique temporary library/stamp files and atomic replacement. Added a concurrent-build regression test.
- Introduced Low-Memory, Balanced, Maximum-Ratio, and Swarm Experimental portable editions.
- Edition metadata selects a default profile without changing the NCE archive format.
- Added edition packaging script and GitHub Actions release workflow.
- Rewrote primary README and added version-selection guide and patch notes.
- Reorganized source into canonical `nce/`, `native/c/`, `tests/`, `benchmarks/`, and `docs/` trees while retaining legacy root-level import shims.
- Added `python -m nce` and a compact public Python API.
- Made package ZIP generation deterministic and added a reproducibility regression test.
- No new codec ID or container format change.

## 1.4.2-alpha — Native NWD1 decoder
- Added native C11 NWD1 expansion decoder in the NCB1 path.
- Kept Python reference fallback and preserved the archive format.
- Measured 3.43×–3.53× verify+extract speedup on one synthetic 5 MiB JSONL archive in Linux x86-64 tests.

## 1.4.1-alpha — Native LZSS
- Added native C11 LZSS encoder and decoder with byte-identical bitstream compatibility.
- Measured 2.44×–2.78× full-pack speedup on three synthetic 5 MiB text corpora in the reported test environment.
- No compression-ratio gain is claimed.

## 1.4.0-alpha — TUI
- Added line-oriented terminal menu and a unified `nce.py` launcher.
- Added archive creation, browsing, verification, extraction, update and diagnostics workflows.

## 1.3.0-alpha — Indexed archive baseline
- Added chunk-indexed `.nce` format, object identity and checksums.
- Added codec IDs 0–5 and candidate selection with raw fallback.

## Notes

All speed numbers are workload- and platform-specific; synthetic results are not universal guarantees. Android/ARM/Termux and Windows/macOS remain unvalidated in this development line.

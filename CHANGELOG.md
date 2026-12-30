# NCE Changelog

This file summarizes user-visible changes. Detailed release notes are in [release patch notes](docs/releases/patch-notes/).

## Unreleased — track policy and compression experiments (2026-12-30)

- Added isolated NHL2 compact Huffman-table research. On seven 256 KiB diagnostic fixtures it saved 2,629 B on direct LZHF, 1,741 B on BMTF+LZHF, and 1,181 B on six applicable NCB1 cases; exact round-trip passed. NHL2 is not readable by the legacy v13 decoder and is not wired into the archive writer.

## Unreleased — track policy and research updates (2026-12-29)

- Defined NCE's two development tracks: Stable (`main`) and Experimental (`experiment/*`), replacing Alpha/Beta labels for new track communication while preserving historical version identifiers.
- Added a promotion gate: exact round-trip, stable archive compatibility, corruption/bounds tests, complete size accounting, repeated performance/RSS benchmarks, CI, and Android/ARM device validation before promotion.
- Clarified that selected proven patches, not an entire experimental branch, move into the next Stable version.
- Expanded BMTF v14 to an 84-process multi-size A/B benchmark: all 42 pairs match on payload length, SHA-256, codec ID and exact round-trip; median process peak RSS savings are 0.88 MiB (256 KiB), 4.01 MiB (1 MiB), and 16.00 MiB (4 MiB) on Linux x86-64. Full archive regression gates remain before promotion.
- Recorded a seven-corpus full-archive hybrid characterization at 256 KiB: BMTF+LZHF wins 4 corpora, NCB1 wins 2, and RAW correctly handles random data; all seven archives round-trip and verify. Ratios are generated-fixture diagnostics only.

## Unreleased — research updates (2026-12-28)

- Added the experimental DPT1 columnar residual layout (wire v2), while preserving wire v1 decoding.
- Added invariant slot folding: repeated byte-identical fields are stored once in template literals rather than repeated residuals.
- Expanded the Drawing Pattern CI benchmark to 42 cases (seven corpora × three profiles × two layouts); all exact round-trips pass across the four-Python CI matrix.
- Added optional categorical-word slots as DPT1 wire v3/v4; default remains OFF and wire v1/v2 behavior is preserved.
- Added opt-in numeric delta residual coding for fixed-width decimal columns: wire v5 columnar and wire v6 columnar + categorical words.
- Expanded the Drawing Pattern CI benchmark to 168 exact-round-trip cases (seven corpora × three profiles × two layouts × two word modes × two delta modes).
- Best diagnostic-fixture selector result: 72,294 B versus 75,516 B direct NCE (3,222 B / 4.27% reduction); complete output is archived at `benchmarks/results/drawing_pattern_numeric_delta_ab_20261228.json`.
- Numeric delta helps structured JSONL and CSV fixtures; the route selector still falls back to direct NCE for logs and random data. Numeric delta and categorical words remain opt-in; no archive integration or codec-ID change.
- Added experimental native C LZSS chain-search v15 in an isolated build target; depth 1 matches v14 output byte-for-byte and the v14 decoder reads all profiles.
- Added a 49-case native LZSS depth sweep. Depth 64 saves 5,356 bytes versus depth 1 on the standalone LZSS payloads, but the full hybrid archive total is unchanged because another codec wins those chunks. The experiment remains opt-in and is not wired into the production worker.
- Added experimental native BMTF v14 scratch reuse: the BWT rank calculation reuses one array, removing one full-length `uint32` workspace without changing NBM1 bytes.
- Added a 14-case isolated-process BMTF A/B benchmark. All seven hybrid payload sizes and codec IDs match; archive payload hashes were not captured; six BMTF-active fixtures show an average 3.95 MiB lower process peak RSS. The profile remains experimental and is not the production default.
- Added the four-role NCE engine-team architecture proposal. This is a design direction, not yet a new production scheduler.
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

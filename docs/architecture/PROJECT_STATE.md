# NCE Project State

**Development model:** two tracks, **Stable** and **Experimental**. NCE remains in early development; new development communication does not use Alpha/Beta stage labels. Historical version identifiers are preserved exactly.

## Track state (checked 2026-12-29)

- **Stable / public reference:** `main` at `003a6dc0ac73170002cbb89faf39d832b9b51cd1`. This branch is not changed by the current research work.
- **Experimental:** `experiment/drawing-v1`. Current work is evaluated against the Stable baseline; experiments are not public release candidates merely because CI passes.
- Promotion uses selected patches only. The whole Experimental branch is never merged automatically into Stable.

The next Stable version has not been assigned a version number. It will be prepared only after the promotion requirements in [NCE_VERSION_TRACKS_ID.md](NCE_VERSION_TRACKS_ID.md) are met.

## Engine organization

One archive engine is being developed around four specialist roles: Core/General, Dictionary/Lexical, Block Transform, and Structural/Predictive. Native C is a cross-cutting accelerator backend, not a fifth archive engine. The role-based coordinator is a design direction; the current production chunk worker still contains a fixed candidate pipeline.

See [NCE Engine Team Architecture v1](NCE_ENGINE_TEAM_ARCHITECTURE_V1_ID.md).

## Non-negotiable constraints

1. No PIP or third-party Python runtime dependencies.
2. Lossless round-trip with SHA-256 verification.
3. Logical object identity must remain separate from content hash.
4. Keep random-access reads and copy-on-write archive editing.
5. Enforce size bounds, safe output paths, corruption/truncation detection.
6. Preserve old archive and codec compatibility unless a format change is explicitly versioned.
7. Report measured ratios, throughput, RAM and stability only; synthetic results are not universal guarantees.
8. Never promote a patch based on a benchmark claim without reproducible source, input hashes, exact output verification, and a comparison against Stable.

## Current Stable capabilities

- NCE4 v0.8 archive reader/writer and codec IDs 0–5.
- Native C11 components for LZHF, word dictionary, BWT/MTF, LZSS, and NWD1 expansion.
- Python TUI and CLI entry points.
- Edition profiles: Low-Memory, Balanced, Maximum-Ratio, Swarm Experimental.
- Unit/integration tests and GitHub Actions workflow.

## Baseline hybrid characterization (2026-12-29)

The full NCE archive worker was measured on seven 256 KiB deterministic diagnostic corpora. It passed 7/7 exact round-trips and 7/7 archive verification checks. Codec selection: BMTF+LZHF 4, NCB1 2, RAW 1, other codecs 0. Random data uses RAW; this avoids expansion but the archive metadata produced a small 0.175% overhead. The text ratios are specific to generated repetitive fixtures and must not be generalized to natural files.

Detailed snapshot: `benchmarks/results/nce_hybrid_codec_winners_v1_20261229.json`.

- **NHL2 compact LZHF header:** 7/7 direct, 7/7 BMTF and 6/6 NCB1 streams round-trip; total payload savings 2,629 B / 1,741 B / 1,181 B on seven synthetic 256 KiB diagnostics. NHL2 is not readable by legacy v13 decoder; remains isolated pending explicit codec/format versioning.

## Experimental results — not yet promoted

- **BMTF v14 scratch reuse:** 84/84 exact round-trips across three target chunk sizes and two repeats; 42/42 hybrid payloads match by length + SHA-256 and codec ID. Median process peak RSS savings: 0.88 MiB (256 KiB), 4.01 MiB (1 MiB), 16.00 MiB (4 MiB), Linux x86-64. Archive-level compatibility regression gates still remain.
- **LZSS v15 chain search:** depth 64 reduces standalone LZSS payload by 5.55% on seven synthetic fixtures, but the complete hybrid archive size did not change. Not a demonstrated archive-level improvement.
- **Drawing/DPT1:** 168/168 diagnostic cases round-trip exactly; best selected route reduced those synthetic diagnostic totals by 4.27%. It is not integrated into the stable archive writer.
- **Four-role coordinator:** documented architecture proposal; not yet a production scheduler.

## Not validated yet

Android/ARM/Termux, Windows, macOS, natural 1 GiB files, power-loss fault injection and independent security review are not asserted as passed. Linux x86-64 is the current development benchmark environment.

## Next engineering gates

1. Run full archive compatibility and corruption-regression tests with the BMTF candidate selected; preserve old-reader compatibility.
2. Validate exact encode/decode compatibility and native C fallback behavior on Android/ARM/Termux.
3. Compare the entire candidate pipeline against Stable using the same natural and synthetic corpus, reporting archive bytes, throughput, peak RSS, and failures.
4. Run full archive regression tests against pre-existing Stable fixtures, not only isolated transform tests.
5. Prepare a selected-patch Stable candidate only after the gates pass; then conduct the user's on-device HP test before declaring the next public Stable build ready.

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

## Experimental results — not yet promoted

- **BMTF v14 scratch reuse:** 14/14 isolated exact round-trips; 7/7 hybrid payload sizes and codec IDs match baseline; the original report did not hash archive payload bytes. Six BMTF-active Linux x86-64 fixtures show a mean 3.95 MiB reduction in process peak RSS. Android/ARM and different chunk sizes remain unvalidated.
- **LZSS v15 chain search:** depth 64 reduces standalone LZSS payload by 5.55% on seven synthetic fixtures, but the complete hybrid archive size did not change. Not a demonstrated archive-level improvement.
- **Drawing/DPT1:** 168/168 diagnostic cases round-trip exactly; best selected route reduced those synthetic diagnostic totals by 4.27%. It is not integrated into the stable archive writer.
- **Four-role coordinator:** documented architecture proposal; not yet a production scheduler.

## Not validated yet

Android/ARM/Termux, Windows, macOS, natural 1 GiB files, power-loss fault injection and independent security review are not asserted as passed. Linux x86-64 is the current development benchmark environment.

## Next engineering gates

1. Repeat BMTF v14 A/B across chunk sizes (including the Stable 256 KiB, 1 MiB, and 4 MiB profiles) and multiple isolated runs.
2. Validate exact encode/decode compatibility and native C fallback behavior on Android/ARM/Termux.
3. Compare the entire candidate pipeline against Stable using the same natural and synthetic corpus, reporting archive bytes, throughput, peak RSS, and failures.
4. Run full archive regression tests against pre-existing Stable fixtures, not only isolated transform tests.
5. Prepare a selected-patch Stable candidate only after the gates pass; then conduct the user's on-device HP test before declaring the next public Stable build ready.

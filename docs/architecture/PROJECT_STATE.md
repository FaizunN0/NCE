# NCE Project State

Current source baseline: **1.4.3-alpha.1**.

NCE is an offline-first, lossless, chunk-indexed archive engine. The Python standard library is the control plane and portable fallback. C11 modules are optional accelerators compiled locally when a supported compiler is available.

## Non-negotiable constraints

1. No PIP or third-party Python runtime dependencies.
2. Lossless round-trip with SHA-256 verification.
3. Logical object identity must remain separate from content hash.
4. Keep random-access reads and copy-on-write archive editing.
5. Enforce size bounds, safe output paths, corruption/truncation detection.
6. Preserve old archive and codec compatibility unless a format change is explicitly versioned.
7. Report measured ratios, throughput, RAM and stability only; synthetic results are not universal guarantees.

## Current state

- NCE4 v0.8 archive reader/writer and codec IDs 0–5.
- Native C11 components for LZHF, word dictionary, BWT/MTF, LZSS, and NWD1 expansion.
- Python TUI and CLI entry points.
- Edition profiles: Low-Memory, Balanced, Maximum-Ratio, Swarm Experimental.
- Unit/integration tests and GitHub Actions workflow.

## Not validated yet

Android/ARM/Termux, Windows, macOS, natural 1 GiB files, power-loss fault injection and independent security review are not asserted as passed. Linux x86-64 is the current development benchmark environment.

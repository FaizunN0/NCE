# Neuralese Compression Engine (NCE)

**NCE** is an offline-first, lossless, chunk-indexed archive engine. It uses a custom `.nce` container, native C11 codec components, and a Python standard-library control layer. No third-party Python packages or PIP installation are required.

> **Development tracks: Stable and Experimental.** NCE is in early development, but new development is organized by two tracks rather than Alpha/Beta labels. **Stable** on `main` is the public reference. **Experimental** contains patches based on Stable; a patch is promoted only after measured improvement and passing compatibility, correctness, performance, memory, and stability gates. Compression results depend on the input; synthetic fixtures are not universal guarantees.

See the [two-track version and promotion policy](docs/architecture/NCE_VERSION_TRACKS_ID.md).

## Choose your edition

All editions use the same engine, archive format, and codec implementations. The only intentional difference is the **default compression profile** and its resource trade-off. You can change the profile later in the TUI or pass `--profile` in the CLI. Archives created by one edition can be opened by another compatible NCE edition.

| Download edition | Default profile | Chunk size | Workers | Best suited for |
|---|---|---:|---:|---|
| **Low-Memory** | `low-memory` | 256 KiB | 1 | Limited RAM, older phones, conservative use |
| **Balanced** | `balanced` | 1 MiB | 1 | Most users; recommended starting point |
| **Maximum-Ratio** | `maximum-ratio` | 4 MiB | 1 | Trying for smaller archives on compressible data; higher RAM use |
| **Swarm Experimental** | `swarm` | 256 KiB | 2 | Testing multi-worker behavior; may not be faster |

The four packages are generated from the same source tree. They are not separate forks and do not remove features. **Swarm is experimental**, and **Maximum-Ratio is not guaranteed to produce the smallest result for every file**.

### Downloads

Official tagged builds publish four ZIP assets on the [GitHub Releases page](https://github.com/FaizunN0/NCE/releases). Select the edition that matches your resource preference. If no release assets are shown yet, use the source checkout and follow the manual edition instructions below.

## Quick start

Requirements: Python 3.10+ (standard library only). A C11 compiler is optional; when available, native components are compiled locally. Python reference paths remain available as fallback where supported.

```bash
python -B nce.py
```

The TUI provides archive creation, open/list, verification, extraction, add/replace/delete, metadata updates, byte-range reads, compact, profile selection, and local diagnostics.

CLI examples:

```bash
python -B nce.py pack archive.nce file.txt
python -B nce.py pack archive.nce file.txt --profile low-memory
python -B nce.py list archive.nce
python -B nce.py verify archive.nce
python -B nce.py extract archive.nce OBJECT_ID restored.txt
```

## Change the default edition

The file `nce_edition.json` controls the default profile for that copy of NCE. Choose one of `low-memory`, `balanced`, `maximum-ratio`, or `swarm`. You can still override it per command with `--profile`, or select another profile inside the TUI.

## Development tracks

- **Stable** (`main`): the public reference build, with known issues reduced and compatibility protected.
- **Experimental** (`experiment/*`): focused patches based on the current Stable baseline. They are not release builds and do not replace Stable automatically.
- Historical identifiers such as `1.4.3-alpha.1` remain unchanged in the version history. New track naming uses Stable and Experimental rather than Alpha/Beta labels.

A patch is eligible for the next Stable only after reproducible A/B evidence, full tests, archive compatibility, and target-device validation. Read the [version-track policy](docs/architecture/NCE_VERSION_TRACKS_ID.md).

## Versions

- **v1.3.0-alpha** — indexed `.nce` archive and codec pipeline (codec IDs 0–5).
- **v1.4.0-alpha** — line-oriented TUI and unified launcher.
- **v1.4.1-alpha** — native C11 LZSS encoder/decoder, preserving the existing bitstream.
- **v1.4.2-alpha** — native C11 NWD1 expansion decoder for the NCB1 pipeline.
- **v1.4.3-alpha.1** — organized source tree, public Python API, reproducible ZIP builds, and validation of all editions. No archive-format change.

See [CHANGELOG.md](CHANGELOG.md), [VERSIONS.md](VERSIONS.md), and [patch notes](docs/releases/patch-notes/).

## Test

```bash
python -B -m unittest discover -s tests -v
python -B nce.py --help
python -B -m nce --help
```

## Compatibility and limitations

- The v1.4 line retains the v1.3 archive format and codec IDs 0–5.
- Native shared libraries are built from C source locally; platform binaries are not bundled.
- Linux x86-64 is the currently validated environment for the v1.4.2 engine benchmarks.
- Android/ARM/Termux, Windows, macOS, large natural 1 GiB data, crash/power-loss injection, and independent security review remain unvalidated.
- Context predictor experiments order-1/order-2 were rejected for production because they increased payload sizes on the tested synthetic corpora.

## Project docs

- Indonesian guide: [README_ID.md](README_ID.md)
- Version selection: [VERSIONS.md](VERSIONS.md)
- Project state: [docs/architecture/PROJECT_STATE.md](docs/architecture/PROJECT_STATE.md)
- v1.4.3 release verification: [docs/releases/NCE_V143_RELEASE_REPORT_ID.md](docs/releases/NCE_V143_RELEASE_REPORT_ID.md)
- Roadmap: [docs/architecture/ROADMAP_V14_ID.md](docs/architecture/ROADMAP_V14_ID.md)
- API contract: [docs/architecture/ENGINE_API_CONTRACT_V14.md](docs/architecture/ENGINE_API_CONTRACT_V14.md)
- Corpus provenance: [docs/benchmarks/CORPUS_PROVENANCE_ID.md](docs/benchmarks/CORPUS_PROVENANCE_ID.md)
- Contributing: [contributing guide](docs/project/CONTRIBUTING_ID.md)
- Source layout maintenance: [structure notes](docs/releases/SOURCE_LAYOUT_REFACTOR.md)
- Layout and package validation: [validation report](docs/reports/NCE_SOURCE_LAYOUT_VALIDATION.md)

## License

MIT. See [LICENSE](LICENSE).

### Regenerate synthetic benchmark inputs

The lightweight edition ZIPs omit the 15 MiB benchmark corpus to avoid duplicating large fixtures in every download. Regenerate the deterministic, assistant-authored test files when needed:

```bash
python -B tools/generate_synthetic_corpus.py
python -B benchmarks/suites/benchmark_compression_v13.py
```

These regenerated inputs are fresh fixtures and should not be presented as byte-identical copies of any earlier report corpus.

## Drawing Text Engine research

**Documentation review: 28 December 2026.** Drawing is currently a text-only research project with two experimental paths: DRW1 token/grammar transforms and DPT1 line-template + exact-residual reconstruction. Neither is integrated into the standard NCE archive writer.

- [Drawing Text Engine status, architecture, benchmark results and roadmap](docs/research/DRAWING_TEXT_ENGINE_STATUS_ID.md) (Indonesian)
- [Research documentation index](docs/research/README_ID.md) (Indonesian)
- Source: `nce/experiments/drawing_v1.py` and `nce/experiments/drawing_pattern_v1.py`

The latest DPT1 A/B run passed exact round-trip for all 168 cases (seven corpora, three profiles, two layouts, categorical-word OFF/ON, and numeric-delta OFF/ON). The best diagnostic-fixture setting was BALANCED + columnar + word slots ON + numeric deltas ON: selected-route total 72,294 B versus 75,516 B for direct NCE, a 3,222 B (4.27%) reduction. Numeric deltas are columnar-only and remain opt-in; Drawing is not integrated into the NCE archive writer.

## Source tree

- `nce/core/` — canonical archive engine and codec pipeline; the public `nce` package exports `NCEWriter`, `NCEReader`, and `NCEArchiveEditor`.
- `nce/native/` — Python bindings to native C implementations.
- `native/c/` — C11 sources and headers; compiled libraries are generated locally.
- `nce/interfaces/` — terminal user interface.
- `nce/config/` — edition/profile loading.
- `tests/unit/`, `tests/integration/` — automated checks grouped by purpose.
- `benchmarks/suites/`, `benchmarks/results/` — benchmark programs and recorded JSON results.
- `docs/` — architecture, format, guides, research, reports, and release history.

Legacy root-level module names are small compatibility shims. New integrations should import from the `nce` package where practical.

> **Repository sync status (27 Dec 2026):** the README, changelog, version guide, edition metadata, and workflow definitions are committed. The full engine source and tests are **not yet present on `main`**, so the GitHub repository is not yet a runnable source checkout. The complete v1.4.3 source bundle remains available as the separately built Source ZIP while source synchronization continues.

# Neuralese Compression Engine (NCE)

**NCE** is an offline-first, lossless, chunk-indexed archive engine. It uses a custom `.nce` container, native C11 codec components, and a Python standard-library control layer. No third-party Python packages or PIP installation are required.

> **Status: experimental alpha.** Compression ratios depend strongly on the input. The supplied benchmark fixtures are synthetic and do not guarantee similar results for arbitrary files.

## v1.4.3-alpha editions

All editions share the same engine, archive format, codec implementations, and features. The edition only selects a default resource profile.

| Edition | Default profile | Chunk size | Workers | Intended use |
|---|---|---:|---:|---|
| Low-Memory | `low-memory` | 256 KiB | 1 | Constrained RAM and conservative use |
| Balanced | `balanced` | 1 MiB | 1 | General starting point |
| Maximum-Ratio | `maximum-ratio` | 4 MiB | 1 | Testing larger chunks on compressible data; uses more working memory |
| Swarm Experimental | `swarm` | 256 KiB | 2 | Experimental parallel-work comparison |

These are profile presets, not separate incompatible formats. Maximum-Ratio is not guaranteed to win on every input, and Swarm is not guaranteed to be faster. The profile can be overridden in the CLI or TUI.

## Quick start

Requirements: Python 3.10+ (standard library only). A C11 compiler is optional; native components are built locally when supported.

```bash
python -B nce.py
```

Example commands:

```bash
python -B nce.py pack archive.nce file.txt
python -B nce.py pack archive.nce file.txt --profile low-memory
python -B nce.py list archive.nce
python -B nce.py verify archive.nce
python -B nce.py extract archive.nce OBJECT_ID restored.txt
```

The TUI includes create, open/list, verify, extract, add, replace, delete, metadata, byte-range read, compact, profile selection, and diagnostics.

## Engine history

- **v1.3.0-alpha** — indexed `.nce` archive and codec pipeline (codec IDs 0–5).
- **v1.4.0-alpha** — line-oriented TUI and unified launcher.
- **v1.4.1-alpha** — native C11 LZSS encoder/decoder, preserving the reference bitstream.
- **v1.4.2-alpha** — native C11 NWD1 expansion decoder in the NCB1 pipeline.
- **v1.4.3-alpha** — edition metadata, profile-specific distributions, documentation, and release packaging. No archive-format change.

See [CHANGELOG.md](CHANGELOG.md), [VERSIONS.md](VERSIONS.md), and [PATCH_NOTES/](PATCH_NOTES/).

## Testing and limitations

Run the test suite with:

```bash
python -B -m unittest discover -s tests -v
python -B nce.py --help
```

The reported v1.4.3 validation included 44 unit/regression tests and create/verify checks for each edition package. Performance figures are workload- and platform-specific; synthetic results are not universal guarantees.

Linux x86-64 is the validated development environment for the current engine benchmarks. Android/ARM/Termux, Windows, macOS, large natural 1 GiB data, crash/power-loss injection, and independent security review remain unvalidated.

## Documentation

- [Version and edition guide](VERSIONS.md)
- [Changelog](CHANGELOG.md)
- [Indonesian README](README_ID.md)
- [Project state](NCE_PROJECT_STATE.md)
- [v1.4.3 verification report](NCE_V143_RELEASE_REPORT_ID.md)
- [Roadmap](ROADMAP_V14_ID.md)
- [Engine API contract](docs/ENGINE_API_CONTRACT_V14.md)
- [Corpus provenance](CORPUS_PROVENANCE_ID.md)
- [Contributing guide](CONTRIBUTING_ID.md)

## License

MIT. See [LICENSE](LICENSE).

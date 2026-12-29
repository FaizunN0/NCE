# NCE versions and editions

## Development tracks

NCE is in early development, but its ongoing work is organized as two tracks:

| Track | Location | Purpose | Release rule |
|---|---|---|---|
| **Stable** | `main` | Public reference; conservative changes, known issues reduced, format compatibility protected | Only reviewed and validated commits are released |
| **Experimental** | `experiment/*` | Focused patches based on the current Stable baseline | Never replaces Stable automatically; each patch must prove its value |

A new Stable version is made from selected, validated patches, not by merging every experiment branch wholesale. The full promotion gate is in [NCE_VERSION_TRACKS_ID.md](docs/architecture/NCE_VERSION_TRACKS_ID.md).

Historical `-alpha` identifiers below are preserved as immutable release-history labels. They describe how those old versions were named, not the naming policy for new development tracks. New work is labelled **Stable** or **Experimental**, not Alpha/Beta.


NCE separates **engine version** from **edition/profile**. A release version identifies the source and compatibility baseline. An edition selects a default resource profile. Editions in the same release do not have different file formats.

## Engine release history (historical identifiers preserved)

| Version | Main change | Archive compatibility |
|---|---|---|
| 1.3.0-alpha | Indexed archive, codec IDs 0–5, native C LZHF/word dictionary/BWT-MTF components | NCE4 v0.8 |
| 1.4.0-alpha | TUI and unified launcher | Same as v1.3 |
| 1.4.1-alpha | Native C LZSS encode/decode | Same bitstream, no new codec ID |
| 1.4.2-alpha | Native C NWD1 expansion decode | Same archive format and codec IDs |
| 1.4.3-alpha | Edition metadata and build matrix; docs and release packaging | Same archive format and codec IDs |
| 1.4.3-alpha.1 | Source-tree organization, public package API, reproducible ZIP builder, validation suite | Same archive format and codec IDs |

## Edition matrix (v1.4.3-alpha.1)

| Edition | Profile | Chunk size | Workers | Trade-off |
|---|---|---:|---:|---|
| Low-Memory | `low-memory` | 256 KiB | 1 | Lower working set; smaller chunks may reduce compression effectiveness |
| Balanced | `balanced` | 1 MiB | 1 | Default compromise between memory and compression |
| Maximum-Ratio | `maximum-ratio` | 4 MiB | 1 | More working memory; yielded smaller results than 1 MiB on some, not all, tested text fixtures |
| Swarm Experimental | `swarm` | 256 KiB | 2 | Parallel work; scaling varies by device, input, and runtime |

All editions include the same features, source, CLI, TUI, native C code, tests, and compatibility behavior. Their `nce_edition.json` sets the initial profile shown by the TUI and used by CLI pack commands unless the user overrides `--profile`.

## What should I download?

- Pick **Low-Memory** for constrained devices or when stability and modest memory use matter most.
- Pick **Balanced** if you do not know which trade-off you need.
- Pick **Maximum-Ratio** when input is large and compressible and higher memory use is acceptable. It is not a universal best-compression switch.
- Pick **Swarm Experimental** only to benchmark parallelism; it is not recommended as the default production choice yet.

## Archive compatibility

These editions share the same NCE4 archive format version and codec IDs 0–5. A profile influences how a new archive is encoded; it does not create a different archive type. Keep the engine version noted in release metadata when sharing files. Future incompatible codec or container changes must increment the format specification and be documented separately.

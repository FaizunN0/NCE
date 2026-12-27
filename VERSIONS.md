# NCE versions and editions

NCE separates engine release version from edition/profile. A release version identifies the source and compatibility baseline. An edition selects a default resource profile; editions within one release use the same archive format.

## Engine history

| Version | Main change | Archive compatibility |
|---|---|---|
| 1.3.0-alpha | Indexed archive, codec IDs 0–5, LZHF/word-dictionary/BWT-MTF pipeline | NCE4 v0.8 |
| 1.4.0-alpha | TUI and unified launcher | Same as v1.3 |
| 1.4.1-alpha | Native C LZSS encode/decode | Same bitstream; no new codec ID |
| 1.4.2-alpha | Native C NWD1 expansion decode | Same format and codec IDs |
| 1.4.3-alpha | Edition metadata, packaging, docs, build matrix | Same format and codec IDs |

## v1.4.3 edition matrix

| Edition | Profile | Chunk size | Workers | Trade-off |
|---|---|---:|---:|---|
| Low-Memory | low-memory | 256 KiB | 1 | Lower working set; smaller chunks may reduce compression effectiveness |
| Balanced | balanced | 1 MiB | 1 | Default compromise |
| Maximum-Ratio | maximum-ratio | 4 MiB | 1 | Higher working memory; smaller results on some, not all, tested fixtures |
| Swarm Experimental | swarm | 256 KiB | 2 | Parallel work; scaling varies by device and input |

All editions include the same features, source, CLI, TUI, native C code, tests, and compatibility behavior. The edition metadata selects the initial profile; users can override it.

## Which edition?

- Low-Memory: constrained RAM or conservative resource use.
- Balanced: recommended starting point when unsure.
- Maximum-Ratio: experiment with larger chunks on compressible inputs; not a universal best-compression setting.
- Swarm Experimental: benchmark parallelism only; not recommended as the default production choice yet.

## Compatibility

All v1.4.3 editions share the NCE4 archive format and codec IDs 0–5. Profiles affect encoding choices, not the archive type. Future incompatible changes must be documented as a format-version change.

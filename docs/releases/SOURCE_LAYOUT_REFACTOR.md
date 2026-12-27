# Source Layout Refactor — v1.4.3-alpha.1

The canonical Python package lives under `nce/`; native C sources live under `native/c/`; tests, tools, benchmarks and documentation are separated by responsibility. Root-level module names remain compatibility shims for existing scripts.

No archive format version or codec ID changed as part of this source organization. Refactoring is not claimed to improve compression ratio or runtime speed. Tests and exact archive round-trips are required before future engine changes.

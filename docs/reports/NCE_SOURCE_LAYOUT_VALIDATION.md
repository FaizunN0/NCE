# Source Layout Validation

The source layout is organized around `nce/`, `native/c/`, `tests/`, `tools/`, `benchmarks/` and `docs/`. Root compatibility shims retain historical import names. The release workflow runs the test suite before building edition ZIPs.

This report describes the intended validation gates; CI status for a commit must be read from the GitHub Actions run, not inferred from this document.

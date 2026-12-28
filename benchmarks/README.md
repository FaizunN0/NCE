# NCE Benchmarks

This directory contains historical benchmark programs and their JSON output records.

**Interpretation:** historical measurements are workload-specific development evidence, not universal guarantees. The supplied corpora are synthetic or assistant-authored; no result implies that arbitrary user files will achieve the same compression ratio or speed.

## Reproduction

From the repository root:

```bash
python -B tools/generate_synthetic_corpus.py
python -B benchmarks/suites/benchmark_compression_v13.py
python -B benchmarks/suites/benchmark_nwd_decode_v142.py
```

Record the exact input SHA-256, source commit, OS/architecture, Python/compiler versions, chunk/profile/worker settings, output archive bytes, encode/decode time, peak RSS, and round-trip verification. Do not compare results from regenerated fixtures as byte-identical unless hashes match.

## Files

- `suites/`: reproducible benchmark drivers.
- `results/`: historical JSON records retained for analysis and regression comparisons.

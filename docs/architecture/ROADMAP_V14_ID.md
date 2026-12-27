# Roadmap NCE v1.4

1. Keep the v1.4.3-alpha.1 source tree as a stable comparison baseline.
2. Strengthen the Python-only path and make native C loading optional and explicit.
3. Improve streaming memory behavior and reduce repeated allocations.
4. Test random-access reads, object updates and crash-safe copy-on-write operations.
5. Expand real-world corpus coverage while preserving exact source hashes and provenance.
6. Add platform CI after native build behavior is tested on each supported target.
7. Evaluate new codecs only when they beat the baseline on ratio, encode/decode time, RAM and stability.

No new codec ID is accepted based on a design claim alone. A proposal must include reproducible fixtures, exact round-trip tests, corruption tests and full resource measurements.

#!/usr/bin/env python3
"""Measure empirical entropy and byte-structure profiles for NCE research corpora.

This benchmark does not compress data. It reports model estimates so later
lossless encoders can be compared against measured byte sizes and compute cost.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nce.experiments.math_model_v1 import analyze_bytes, MAX_ANALYSIS_BYTES


def collect_corpora(root: Path, include_generated: bool, generated_only: bool, self_test: bool):
    corpora: list[tuple[str, bytes]] = []
    if not generated_only:
        docs = (
            "README_ID.md", "README.md", "CHANGELOG.md", "VERSIONS.md",
            "docs/architecture/NCE_V13_COMPRESSION_DESIGN_ID.md",
            "docs/reports/NCE_V14_BENCHMARK_REPORT_ID.md",
        )
        for relative in docs:
            source = root / relative
            if source.is_file():
                corpora.append((relative, source.read_bytes()))
        if self_test:
            sentence = "struktur kalimat berulang menyimpan pola yang sama. "
            corpora.append(("self_test_repeated_text", (sentence * 1200).encode("utf-8")))
            corpora.append(("self_test_high_entropy", bytes((i * 73 + 19) & 255 for i in range(32768))))
            corpora.append(("self_test_runs", b"A" * 16384 + b"BC" * 8192))
    if include_generated or generated_only:
        corpus_dir = root / "corpus"
        if corpus_dir.is_dir():
            for source in sorted(corpus_dir.iterdir()):
                if source.is_file():
                    corpora.append((f"corpus/{source.name}", source.read_bytes()))
    return corpora


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--chunk-sizes", default="65536,262144,1048576,4194304")
    parser.add_argument("--include-generated", action="store_true")
    parser.add_argument("--generated-only", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    try:
        chunk_sizes = sorted({int(item) for item in args.chunk_sizes.split(",")})
    except ValueError as exc:
        parser.error(f"invalid chunk-size list: {exc}")
    if not chunk_sizes or any(item <= 0 or item > MAX_ANALYSIS_BYTES for item in chunk_sizes):
        parser.error(f"chunk sizes must be 1..{MAX_ANALYSIS_BYTES}")

    root = args.root.resolve()
    corpora = collect_corpora(root, args.include_generated, args.generated_only, args.self_test)
    rows = []
    for name, raw in corpora:
        for chunk_size in chunk_sizes:
            chunks = [raw[index:index + chunk_size] for index in range(0, len(raw), chunk_size)] or [b""]
            metrics = [analyze_bytes(block) for block in chunks]
            profiles = Counter(item["profile"] for item in metrics)
            size_total = sum(item["input_bytes"] for item in metrics)
            weighted_h0 = sum(item["entropy_zero_order_bits_per_byte"] * item["input_bytes"] for item in metrics) / size_total if size_total else 0.0
            weighted_h1 = sum(item["entropy_first_order_bits_per_byte"] * item["input_bytes"] for item in metrics) / size_total if size_total else 0.0
            row = {
                "corpus": name,
                "source_sha256": hashlib.sha256(raw).hexdigest(),
                "raw_bytes": len(raw),
                "chunk_size": chunk_size,
                "chunks": len(chunks),
                "weighted_h0_bits_per_byte": round(weighted_h0, 8),
                "weighted_h1_bits_per_byte": round(weighted_h1, 8),
                "run_redundancy_ratio_average": round(sum(item["run_redundancy_ratio"] for item in metrics) / len(metrics), 8),
                "unique_pair_count_sum": sum(item["unique_adjacent_pairs"] for item in metrics),
                "profile_counts": dict(sorted(profiles.items())),
                "chunk_metrics": metrics,
            }
            rows.append(row)

    report = {
        "experiment": "NCE mathematical entropy and byte-structure profile",
        "version": 1,
        "interpretation": {
            "H0": "Empirical zero-order byte entropy; idealized estimate only.",
            "H1": "Empirical first-order conditional byte entropy; idealized estimate only.",
            "warning": "Neither estimate includes model/header/framing overhead or promises an achievable file size. No source bytes are changed.",
        },
        "chunk_sizes": chunk_sizes,
        "corpora": len(corpora),
        "cases": len(rows),
        "rows": rows,
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    print(serialized)
    target = args.output or (root / "benchmarks" / "results" / "math_model_v1.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(serialized + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

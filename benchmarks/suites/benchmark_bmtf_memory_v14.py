#!/usr/bin/env python3
"""Compare original and scratch-reuse BMTF in isolated full-hybrid NCE processes."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CORPORA = ("repeated-text", "structured-jsonl", "csv", "python-source", "logs", "multilingual", "random")


def peak_rss_bytes() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def child(corpus: str, size: int, mode: str) -> dict[str, object]:
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
    from benchmarks.suites.benchmark_drawing_v1 import _decode_best
    import nce.core.engine_v13 as engine
    import nce.core.bmtf_v13 as bmtf_module
    import nce.core.combined_v13 as combined_module
    from nce.native.bmtf_native_v13 import NativeBMTFV13

    codec_class = NativeBMTFV13
    if mode == "candidate":
        from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14
        codec_class = NativeBMTFMemoryV14
    bmtf_module.NativeBMTFMemoryV14 = codec_class
    combined_module.NativeBMTFMemoryV14 = codec_class

    raw = _corpus(corpus, size)
    source_digest = hashlib.sha256(raw).hexdigest()
    started = time.perf_counter()
    payload, codec_id, raw_fallback = engine._compress_chunk_worker(raw, "native")
    encode_seconds = time.perf_counter() - started
    restored = _decode_best(payload, codec_id, len(raw))
    if restored != raw or hashlib.sha256(restored).hexdigest() != source_digest:
        raise SystemExit("hybrid BMTF memory profile failed exact round-trip")
    return {
        "corpus": corpus, "mode": mode, "target_chunk_bytes": size,
        "input_bytes": len(raw),
        "source_sha256": source_digest, "payload_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "codec_id": codec_id, "raw_fallback": bool(raw_fallback),
        "encode_seconds": round(encode_seconds, 6), "roundtrip_exact": True,
        "peak_rss_bytes": peak_rss_bytes(), "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def parse_sizes(value: str) -> list[int]:
    try:
        sizes = [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("sizes must be comma-separated integers") from exc
    if not sizes or any(size < 4096 or size > 4 * 1024 * 1024 for size in sizes):
        raise argparse.ArgumentTypeError("each size must be between 4096 and 4194304 bytes")
    if len(set(sizes)) != len(sizes):
        raise argparse.ArgumentTypeError("duplicate chunk sizes are not allowed")
    return sizes


def median(values: list[int | float]) -> int | float:
    return statistics.median(values)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1024 * 1024)
    parser.add_argument("--sizes", type=parse_sizes, help="comma-separated chunk sizes for a multi-size sweep")
    parser.add_argument("--repeats", type=int, default=1, help="independent process pairs per corpus and size (1-10)")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    parser.add_argument("--child-mode", choices=("baseline", "candidate"))
    args = parser.parse_args()

    if args.child_corpus:
        if args.child_mode not in ("baseline", "candidate"):
            parser.error("--child-mode is required for child execution")
        if not 4096 <= args.size <= 4 * 1024 * 1024:
            parser.error("--size must be between 4096 and 4194304 bytes")
        print(json.dumps(child(args.child_corpus, args.size, args.child_mode), sort_keys=True))
        return 0
    if not 1 <= args.repeats <= 10:
        parser.error("--repeats must be between 1 and 10")
    sizes = args.sizes if args.sizes is not None else [args.size]
    if any(not 4096 <= size <= 4 * 1024 * 1024 for size in sizes):
        parser.error("each chunk size must be between 4096 and 4194304 bytes")

    script = str(Path(__file__).resolve())
    results: list[dict[str, object]] = []
    for size in sizes:
        for corpus in CORPORA:
            for repeat in range(args.repeats):
                modes = ("baseline", "candidate") if repeat % 2 == 0 else ("candidate", "baseline")
                for mode in modes:
                    proc = subprocess.run(
                        [sys.executable, "-B", script, "--child-corpus", corpus,
                         "--child-mode", mode, "--size", str(size)],
                        check=True, capture_output=True, text=True,
                        env={**os.environ, "PYTHONHASHSEED": "0"},
                    )
                    row = json.loads(proc.stdout.strip().splitlines()[-1])
                    row["repeat"] = repeat + 1
                    results.append(row)

    comparison: list[dict[str, object]] = []
    for size in sizes:
        for corpus in CORPORA:
            for repeat in range(1, args.repeats + 1):
                baseline = next(row for row in results if row["target_chunk_bytes"] == size and row["corpus"] == corpus and row["repeat"] == repeat and row["mode"] == "baseline")
                candidate = next(row for row in results if row["target_chunk_bytes"] == size and row["corpus"] == corpus and row["repeat"] == repeat and row["mode"] == "candidate")
                same_size = baseline["payload_bytes"] == candidate["payload_bytes"]
                same_hash = baseline["payload_sha256"] == candidate["payload_sha256"]
                comparison.append({
                    "target_chunk_bytes": size, "corpus": corpus, "repeat": repeat,
                    "baseline_input_bytes": baseline["input_bytes"],
                    "candidate_input_bytes": candidate["input_bytes"],
                    "baseline_payload_bytes": baseline["payload_bytes"],
                    "candidate_payload_bytes": candidate["payload_bytes"],
                    "same_payload_size": same_size, "same_payload_sha256": same_hash,
                    "same_payload_bytes": bool(same_size and same_hash),
                    "same_codec_id": baseline["codec_id"] == candidate["codec_id"],
                    "baseline_peak_rss_bytes": baseline["peak_rss_bytes"],
                    "candidate_peak_rss_bytes": candidate["peak_rss_bytes"],
                    "peak_rss_delta_bytes": baseline["peak_rss_bytes"] - candidate["peak_rss_bytes"],
                    "baseline_encode_seconds": baseline["encode_seconds"],
                    "candidate_encode_seconds": candidate["encode_seconds"],
                    "candidate_roundtrip_exact": candidate["roundtrip_exact"],
                })

    size_summary = []
    for size in sizes:
        pairs = [pair for pair in comparison if pair["target_chunk_bytes"] == size]
        size_summary.append({
            "target_chunk_bytes": size, "pairs": len(pairs),
            "payload_identical_pairs": sum(bool(pair["same_payload_bytes"]) for pair in pairs),
            "codec_identical_pairs": sum(bool(pair["same_codec_id"]) for pair in pairs),
            "median_baseline_peak_rss_bytes": median([int(pair["baseline_peak_rss_bytes"]) for pair in pairs]),
            "median_candidate_peak_rss_bytes": median([int(pair["candidate_peak_rss_bytes"]) for pair in pairs]),
            "median_peak_rss_saved_bytes": median([int(pair["peak_rss_delta_bytes"]) for pair in pairs]),
            "median_baseline_encode_seconds": median([float(pair["baseline_encode_seconds"]) for pair in pairs]),
            "median_candidate_encode_seconds": median([float(pair["candidate_encode_seconds"]) for pair in pairs]),
        })
    report = {
        "benchmark": "NCE BMTF v14 scratch-array reuse multi-size repeated A/B",
        "sizes_bytes": sizes, "repeats": args.repeats, "corpora": list(CORPORA),
        "results": results, "comparison": comparison, "size_summary": size_summary,
        "summary": {
            "cases": len(results), "pairs": len(comparison),
            "exact_roundtrip_cases": sum(bool(row["roundtrip_exact"]) for row in results),
            "payload_size_equal_pairs": sum(bool(row["same_payload_size"]) for row in comparison),
            "payload_identical_pairs": sum(bool(row["same_payload_bytes"]) for row in comparison),
            "codec_identical_pairs": sum(bool(row["same_codec_id"]) for row in comparison),
            "rss_reduced_pairs": sum(int(row["peak_rss_delta_bytes"]) > 0 for row in comparison),
        },
        "interpretation": (
            "Each result is measured in a separate child process. Payload equality is verified "
            "with both payload length and SHA-256, not length alone. Peak RSS is process-wide "
            "ru_maxrss and includes runtime/allocator effects; compare repeated paired runs."
        ),
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    expected_pairs = len(sizes) * len(CORPORA) * args.repeats
    if len(results) != expected_pairs * 2 or len(comparison) != expected_pairs:
        raise SystemExit("BMTF memory A/B benchmark returned an incomplete result set")
    if any(not row["roundtrip_exact"] for row in results):
        raise SystemExit("BMTF memory A/B benchmark failed exact round-trip")
    if any(not row["same_payload_bytes"] or not row["same_codec_id"] for row in comparison):
        raise SystemExit("BMTF memory optimization changed hybrid payload bytes or codec ID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

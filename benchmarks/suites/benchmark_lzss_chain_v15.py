#!/usr/bin/env python3
"""Measure LZSS v15 chain search and its effect on the full NCE hybrid worker."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CORPORA = (
    "repeated-text", "structured-jsonl", "csv", "python-source",
    "logs", "multilingual", "random",
)
DEPTHS = (1, 2, 4, 8, 16, 32, 64)
CODE_NAMES = {
    0: "RAW", 1: "LZSS", 2: "LZHF", 3: "NWD1+LZHF",
    4: "BMTF+LZHF", 5: "NCB1",
}


def _peak_rss_bytes() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def _child(corpus: str, size: int, depth: int) -> dict:
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
    from benchmarks.suites.benchmark_drawing_v1 import _decode_best
    from nce.core import engine_v13 as engine
    from nce.native.lzss_chain_v15 import NativeLZSSChainV15
    from nce.native.lzss_native_v14 import NativeLZSSCodecV14

    raw = _corpus(corpus, size)
    baseline_lzss = NativeLZSSCodecV14()
    candidate_lzss = NativeLZSSChainV15(depth)

    started = time.perf_counter()
    baseline_lzss_payload = baseline_lzss.compress(raw)
    baseline_lzss_encode = time.perf_counter() - started
    started = time.perf_counter()
    baseline_lzss_restored = baseline_lzss.decompress(baseline_lzss_payload, len(raw))
    baseline_lzss_decode = time.perf_counter() - started

    started = time.perf_counter()
    candidate_lzss_payload = candidate_lzss.compress(raw)
    candidate_lzss_encode = time.perf_counter() - started
    started = time.perf_counter()
    candidate_lzss_restored = candidate_lzss.decompress(candidate_lzss_payload, len(raw))
    candidate_lzss_decode = time.perf_counter() - started

    if baseline_lzss_restored != raw or candidate_lzss_restored != raw:
        raise SystemExit("standalone LZSS round-trip failed")
    if depth == 1 and candidate_lzss_payload != baseline_lzss_payload:
        raise SystemExit("depth-1 LZSS output differs from v14 baseline")

    started = time.perf_counter()
    baseline_payload, baseline_codec, baseline_raw = engine._compress_chunk_worker(raw, "native")
    baseline_hybrid_encode = time.perf_counter() - started
    started = time.perf_counter()
    baseline_restored = _decode_best(baseline_payload, baseline_codec, len(raw))
    baseline_hybrid_decode = time.perf_counter() - started
    if baseline_restored != raw:
        raise SystemExit("baseline NCE hybrid round-trip failed")

    original_lzss_backend = engine._lzss_compress_backend
    engine._lzss_compress_backend = lambda block, codec_backend="native": candidate_lzss.compress(block)
    try:
        started = time.perf_counter()
        candidate_payload, candidate_codec, candidate_raw = engine._compress_chunk_worker(raw, "native")
        candidate_hybrid_encode = time.perf_counter() - started
    finally:
        engine._lzss_compress_backend = original_lzss_backend

    started = time.perf_counter()
    candidate_restored = _decode_best(candidate_payload, candidate_codec, len(raw))
    candidate_hybrid_decode = time.perf_counter() - started
    if candidate_restored != raw:
        raise SystemExit("candidate NCE hybrid round-trip failed")

    return {
        "corpus": corpus,
        "depth": depth,
        "raw_bytes": len(raw),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "baseline_lzss_bytes": len(baseline_lzss_payload),
        "candidate_lzss_bytes": len(candidate_lzss_payload),
        "lzss_saved_vs_v14_bytes": len(baseline_lzss_payload) - len(candidate_lzss_payload),
        "baseline_lzss_encode_seconds": round(baseline_lzss_encode, 6),
        "candidate_lzss_encode_seconds": round(candidate_lzss_encode, 6),
        "baseline_lzss_decode_seconds": round(baseline_lzss_decode, 6),
        "candidate_lzss_decode_seconds": round(candidate_lzss_decode, 6),
        "baseline_hybrid_bytes": len(baseline_payload),
        "candidate_hybrid_bytes": len(candidate_payload),
        "hybrid_saved_vs_v14_bytes": len(baseline_payload) - len(candidate_payload),
        "baseline_hybrid_codec": CODE_NAMES.get(baseline_codec, "UNKNOWN"),
        "candidate_hybrid_codec": CODE_NAMES.get(candidate_codec, "UNKNOWN"),
        "baseline_raw_fallback": bool(baseline_raw),
        "candidate_raw_fallback": bool(candidate_raw),
        "baseline_hybrid_encode_seconds": round(baseline_hybrid_encode, 6),
        "candidate_hybrid_encode_seconds": round(candidate_hybrid_encode, 6),
        "baseline_hybrid_decode_seconds": round(baseline_hybrid_decode, 6),
        "candidate_hybrid_decode_seconds": round(candidate_hybrid_decode, 6),
        "roundtrip_exact": True,
        "process_peak_rss_bytes": _peak_rss_bytes(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=65536)
    parser.add_argument("--depths", default="1,2,4,8,16,32,64")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    parser.add_argument("--child-depth", type=int)
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")

    if args.child_corpus:
        if args.child_depth not in DEPTHS:
            parser.error(f"--child-depth must be one of {DEPTHS}")
        print(json.dumps(_child(args.child_corpus, args.size, args.child_depth), sort_keys=True))
        return 0

    try:
        depths = tuple(int(part.strip()) for part in args.depths.split(",") if part.strip())
    except ValueError:
        parser.error("--depths must be comma-separated integers")
    if not depths or any(depth not in DEPTHS for depth in depths) or len(set(depths)) != len(depths):
        parser.error(f"--depths must contain unique values from {DEPTHS}")

    script = str(Path(__file__).resolve())
    rows = []
    for corpus in CORPORA:
        for depth in depths:
            proc = subprocess.run(
                [sys.executable, "-B", script, "--child-corpus", corpus,
                 "--child-depth", str(depth), "--size", str(args.size)],
                check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
            rows.append(json.loads(proc.stdout.strip().splitlines()[-1]))

    summaries = []
    for depth in depths:
        subset = [row for row in rows if row["depth"] == depth]
        baseline_lzss = sum(row["baseline_lzss_bytes"] for row in subset)
        candidate_lzss = sum(row["candidate_lzss_bytes"] for row in subset)
        baseline_hybrid = sum(row["baseline_hybrid_bytes"] for row in subset)
        candidate_hybrid = sum(row["candidate_hybrid_bytes"] for row in subset)
        summaries.append({
            "depth": depth,
            "corpora": len(subset),
            "exact_roundtrip_cases": sum(row["roundtrip_exact"] for row in subset),
            "baseline_lzss_bytes": baseline_lzss,
            "candidate_lzss_bytes": candidate_lzss,
            "lzss_saved_vs_v14_bytes": baseline_lzss - candidate_lzss,
            "baseline_hybrid_bytes": baseline_hybrid,
            "candidate_hybrid_bytes": candidate_hybrid,
            "hybrid_saved_vs_v14_bytes": baseline_hybrid - candidate_hybrid,
            "baseline_hybrid_encode_seconds": round(
                sum(row["baseline_hybrid_encode_seconds"] for row in subset), 6
            ),
            "candidate_hybrid_encode_seconds": round(
                sum(row["candidate_hybrid_encode_seconds"] for row in subset), 6
            ),
            "candidate_lzss_encode_seconds": round(
                sum(row["candidate_lzss_encode_seconds"] for row in subset), 6
            ),
            "candidate_lzss_decode_seconds": round(
                sum(row["candidate_lzss_decode_seconds"] for row in subset), 6
            ),
            "candidate_hybrid_codec_distribution": {
                name: sum(row["candidate_hybrid_codec"] == name for row in subset)
                for name in CODE_NAMES.values()
            },
            "process_peak_rss_max_bytes": max(row["process_peak_rss_bytes"] for row in subset),
        })

    report = {
        "benchmark": "NCE native LZSS v15 bounded chain-depth sweep",
        "input_size_target": args.size,
        "depths": list(depths),
        "corpora": list(CORPORA),
        "results": rows,
        "summary_by_depth": summaries,
        "interpretation": (
            "The v15 experiment changes encoder match search only. Token syntax and "
            "the v14 decoder remain compatible. Depth 1 is required to match v14 output "
            "byte-for-byte; deeper profiles are not production defaults."
        ),
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if len(rows) != len(CORPORA) * len(depths):
        raise SystemExit("LZSS chain sweep result count mismatch")
    if any(not row["roundtrip_exact"] for row in rows):
        raise SystemExit("LZSS chain sweep failed exact round-trip")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

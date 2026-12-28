#!/usr/bin/env python3
"""Sweep LZHF match-chain depths through the complete native NCE hybrid worker."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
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
CODE_NAMES = {
    0: "RAW", 1: "LZSS", 2: "LZHF", 3: "NWD1+LZHF",
    4: "BMTF+LZHF", 5: "NCB1",
}


def _corpus(name: str, size: int) -> bytes:
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus as make
    return make(name, size)


def _peak_rss() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def _child(corpus: str, size: int, depth: int) -> dict:
    import nce.core.engine_v13 as engine
    from benchmarks.suites.benchmark_drawing_v1 import _decode_best
    from nce.native.lzhf_search_v14 import NativeLZHFSearchCodecV14

    raw = _corpus(corpus, size)
    tuned = NativeLZHFSearchCodecV14(depth)
    original_get = engine._get_native_lzhf_v13
    original_compress = engine._lzhf_compress_backend
    engine._get_native_lzhf_v13 = lambda: tuned
    engine._lzhf_compress_backend = lambda block, backend="native": tuned.compress(block)
    try:
        started = time.perf_counter()
        payload, codec_id, raw_fallback = engine._compress_chunk_worker(raw, "native")
        encode_seconds = time.perf_counter() - started
    finally:
        engine._get_native_lzhf_v13 = original_get
        engine._lzhf_compress_backend = original_compress

    started = time.perf_counter()
    restored = _decode_best(payload, codec_id, len(raw))
    decode_seconds = time.perf_counter() - started
    digest = hashlib.sha256(raw).hexdigest()
    return {
        "corpus": corpus,
        "depth": depth,
        "raw_bytes": len(raw),
        "selected_codec_id": codec_id,
        "selected_codec": CODE_NAMES.get(codec_id, "UNKNOWN"),
        "raw_fallback": bool(raw_fallback),
        "payload_bytes": len(payload),
        "payload_to_raw_ratio": len(payload) / max(1, len(raw)),
        "encode_seconds": round(encode_seconds, 6),
        "decode_seconds": round(decode_seconds, 6),
        "roundtrip_exact": restored == raw,
        "source_sha256": digest,
        "restored_sha256": hashlib.sha256(restored).hexdigest(),
        "process_peak_rss_bytes": _peak_rss(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def main() -> int:
    from nce.native.lzhf_search_v14 import DEPTHS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=262144)
    parser.add_argument("--depths", default="64,128,256,512,1024")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    parser.add_argument("--child-depth", type=int)
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")

    if args.child_corpus:
        if args.child_depth not in DEPTHS:
            parser.error("--child-depth must be a supported profile")
        print(json.dumps(_child(args.child_corpus, args.size, args.child_depth), sort_keys=True))
        return 0

    try:
        depths = [int(part) for part in args.depths.split(",")]
    except ValueError:
        parser.error("--depths must be comma-separated integers")
    if not depths or any(depth not in DEPTHS for depth in depths) or len(set(depths)) != len(depths):
        parser.error(f"--depths must be unique values from {DEPTHS}")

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

    by_corpus = {}
    for corpus in CORPORA:
        subset = [row for row in rows if row["corpus"] == corpus]
        baseline = next((row for row in subset if row["depth"] == 128), None)
        best = min(subset, key=lambda row: (row["payload_bytes"], row["depth"]))
        by_corpus[corpus] = {
            "baseline_128_bytes": baseline["payload_bytes"] if baseline else None,
            "best_depth": best["depth"],
            "best_payload_bytes": best["payload_bytes"],
            "best_saved_vs_128_bytes": (
                baseline["payload_bytes"] - best["payload_bytes"] if baseline else None
            ),
            "best_codec": best["selected_codec"],
        }

    depth_summary = []
    for depth in depths:
        subset = [row for row in rows if row["depth"] == depth]
        baseline_total = sum(
            row["payload_bytes"] for row in rows
            if row["depth"] == 128 and row["corpus"] in {r["corpus"] for r in subset}
        ) if depth != 128 else sum(row["payload_bytes"] for row in subset)
        total = sum(row["payload_bytes"] for row in subset)
        base = sum(
            row["payload_bytes"] for row in rows
            if row["depth"] == 128 and row["corpus"] in {r["corpus"] for r in subset}
        )
        depth_summary.append({
            "depth": depth,
            "total_payload_bytes": total,
            "saved_vs_depth_128_bytes": base - total,
            "total_encode_seconds": round(sum(row["encode_seconds"] for row in subset), 6),
            "total_decode_seconds": round(sum(row["decode_seconds"] for row in subset), 6),
            "exact_roundtrip_cases": sum(row["roundtrip_exact"] for row in subset),
            "codec_distribution": {
                name: sum(row["selected_codec"] == name for row in subset)
                for name in CODE_NAMES.values()
            },
            "process_peak_rss_max_bytes": max(row["process_peak_rss_bytes"] for row in subset),
        })

    report = {
        "benchmark": "NCE full hybrid LZHF search-depth sweep v1",
        "input_size_target": args.size,
        "depths": depths,
        "corpora": list(CORPORA),
        "results": rows,
        "per_corpus_best": by_corpus,
        "summary_by_depth": depth_summary,
        "interpretation": (
            "Depth changes only encoder match-search effort. NHL1 bitstream and the "
            "default production depth-128 decoder remain compatible. Corpus fixtures "
            "are deterministic diagnostics, not universal compression guarantees."
        ),
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if any(not row["roundtrip_exact"] or row["source_sha256"] != row["restored_sha256"] for row in rows):
        raise SystemExit("LZHF depth profile failed exact round-trip")
    if len(rows) != len(CORPORA) * len(depths):
        raise SystemExit("LZHF depth sweep result count mismatch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

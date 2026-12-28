#!/usr/bin/env python3
"""Compare direct NCE, legacy adaptive Drawing and wider Drawing-v2 on repo files."""
from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nce.experiments import drawing_v1
from benchmarks.suites.benchmark_drawing_v1 import _decode_best
from nce_engine_v13 import _compress_chunk_worker

CORPUS_PATHS = (
    "README_ID.md", "README.md", "CHANGELOG.md", "VERSIONS.md",
    "nce/experiments/drawing_v1.py",
    "nce/experiments/multi_transform_selector_v1.py",
    "nce/experiments/hybrid_selector_v1.py",
    "nce/experiments/hybrid_worker_v2.py",
    "nce/core/bmtf_v13.py",
    "nce/core/worddict_v13.py",
    "nce/core/combined_v13.py",
    "docs/research/DRAWING_ADAPTIVE_HYBRID_V1_ID.md",
)

def _run_corpus(name: str, raw: bytes, chunk_size: int) -> dict:
    direct_bytes = legacy_bytes = v2_bytes = 0
    direct_encode = legacy_transform_encode = legacy_inner_encode = 0.0
    v2_transform_encode = v2_inner_encode = 0.0
    direct_decode = legacy_decode = v2_decode = 0.0
    legacy_wins = v2_wins = v2_beats_legacy = 0
    selected = {"NCE": 0, "Drawing-v1+NCE": 0, "Drawing-v2+NCE": 0}
    chunks = [raw[i:i + chunk_size] for i in range(0, len(raw), chunk_size)] or [b""]

    for block in chunks:
        started = time.perf_counter()
        direct_payload, direct_codec, _ = _compress_chunk_worker(block, "native")
        direct_encode += time.perf_counter() - started
        direct_bytes += len(direct_payload)
        started = time.perf_counter()
        if _decode_best(direct_payload, direct_codec, len(block)) != block:
            raise SystemExit(f"direct NCE mismatch: {name}")
        direct_decode += time.perf_counter() - started

        started = time.perf_counter()
        legacy_transform, _legacy_report = drawing_v1.encode_adaptive(block)
        legacy_transform_encode += time.perf_counter() - started
        legacy_total = None
        if legacy_transform is not None:
            started = time.perf_counter()
            legacy_inner, legacy_codec, _ = _compress_chunk_worker(legacy_transform, "native")
            legacy_inner_encode += time.perf_counter() - started
            legacy_total = 4 + len(legacy_inner)
            started = time.perf_counter()
            restored = _decode_best(legacy_inner, legacy_codec, len(legacy_transform))
            if drawing_v1.decode(restored, len(block)) != block:
                raise SystemExit(f"legacy Drawing mismatch: {name}")
            legacy_decode += time.perf_counter() - started
            legacy_bytes += legacy_total
        else:
            legacy_bytes += len(direct_payload)

        started = time.perf_counter()
        v2_transform, _v2_report = drawing_v1.encode_adaptive_v2(block)
        v2_transform_encode += time.perf_counter() - started
        v2_total = None
        if v2_transform is not None:
            started = time.perf_counter()
            v2_inner, v2_codec, _ = _compress_chunk_worker(v2_transform, "native")
            v2_inner_encode += time.perf_counter() - started
            v2_total = 4 + len(v2_inner)
            started = time.perf_counter()
            restored = _decode_best(v2_inner, v2_codec, len(v2_transform))
            if drawing_v1.decode(restored, len(block)) != block:
                raise SystemExit(f"Drawing-v2 mismatch: {name}")
            v2_decode += time.perf_counter() - started
            v2_bytes += v2_total
        else:
            v2_bytes += len(direct_payload)

        candidates = [
            (len(direct_payload), "NCE"),
            (legacy_total if legacy_total is not None else len(direct_payload), "Drawing-v1+NCE"),
            (v2_total if v2_total is not None else len(direct_payload), "Drawing-v2+NCE"),
        ]
        selected[min(candidates, key=lambda item: item[0])[1]] += 1
        legacy_wins += int(legacy_total is not None and legacy_total < len(direct_payload))
        v2_wins += int(v2_total is not None and v2_total < len(direct_payload))
        v2_beats_legacy += int(
            v2_total is not None
            and v2_total < (legacy_total if legacy_total is not None else len(direct_payload))
        )

    return {
        "corpus": name,
        "raw_bytes": len(raw),
        "chunks": len(chunks),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "direct_nce_payload_bytes": direct_bytes,
        "drawing_v1_candidate_bytes": legacy_bytes,
        "drawing_v2_candidate_bytes": v2_bytes,
        "drawing_v1_saved_vs_nce_bytes": direct_bytes - legacy_bytes,
        "drawing_v2_saved_vs_nce_bytes": direct_bytes - v2_bytes,
        "drawing_v2_saved_vs_v1_bytes": legacy_bytes - v2_bytes,
        "drawing_v1_winning_chunks": legacy_wins,
        "drawing_v2_winning_chunks": v2_wins,
        "drawing_v2_beats_v1_chunks": v2_beats_legacy,
        "selected_route_distribution": selected,
        "encode_seconds": {
            "direct_nce": round(direct_encode, 6),
            "drawing_v1_transform": round(legacy_transform_encode, 6),
            "drawing_v1_nested_nce": round(legacy_inner_encode, 6),
            "drawing_v1_total": round(legacy_transform_encode + legacy_inner_encode, 6),
            "drawing_v2_transform": round(v2_transform_encode, 6),
            "drawing_v2_nested_nce": round(v2_inner_encode, 6),
            "drawing_v2_total": round(v2_transform_encode + v2_inner_encode, 6),
        },
        "decode_seconds": {
            "direct_nce": round(direct_decode, 6),
            "drawing_v1_plus_nce": round(legacy_decode, 6),
            "drawing_v2_plus_nce": round(v2_decode, 6),
        },
        "exact_roundtrip": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunk-size", type=int, default=65536)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 4096 <= args.chunk_size <= drawing_v1.MAX_RAW_BYTES:
        parser.error("chunk size must be between 4096 and 4 MiB")

    rows = []
    for relative in CORPUS_PATHS:
        path = ROOT / relative
        if path.is_file():
            raw = path.read_bytes()
            if raw:
                rows.append(_run_corpus(relative, raw, args.chunk_size))
    if not rows:
        raise SystemExit("no repository corpus files were found")

    report = {
        "benchmark": "NCE Drawing-v2 repo corpus comparison",
        "chunk_size": args.chunk_size,
        "corpus_origin": "checked-in NCE documentation and source files; no personal user corpus",
        "rows": rows,
        "summary": {
            "corpora": len(rows),
            "exact_roundtrip_corpora": sum(row["exact_roundtrip"] for row in rows),
            "direct_nce_bytes": sum(row["direct_nce_payload_bytes"] for row in rows),
            "drawing_v1_candidate_bytes": sum(row["drawing_v1_candidate_bytes"] for row in rows),
            "drawing_v2_candidate_bytes": sum(row["drawing_v2_candidate_bytes"] for row in rows),
            "drawing_v1_saved_vs_nce_bytes": sum(row["drawing_v1_saved_vs_nce_bytes"] for row in rows),
            "drawing_v2_saved_vs_nce_bytes": sum(row["drawing_v2_saved_vs_nce_bytes"] for row in rows),
            "drawing_v2_saved_vs_v1_bytes": sum(row["drawing_v2_saved_vs_v1_bytes"] for row in rows),
            "drawing_v1_winning_chunks": sum(row["drawing_v1_winning_chunks"] for row in rows),
            "drawing_v2_winning_chunks": sum(row["drawing_v2_winning_chunks"] for row in rows),
            "drawing_v2_beats_v1_chunks": sum(row["drawing_v2_beats_v1_chunks"] for row in rows),
        },
        "process_peak_rss_bytes": int(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            * (1024 if sys.platform != "darwin" else 1)
        ),
        "warning": "Repository source files are reproducible development fixtures, not independent natural text, binary, compressed, encrypted or mixed user files.",
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if report["summary"]["exact_roundtrip_corpora"] != len(rows):
        raise SystemExit("one or more corpora failed exact round-trip")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

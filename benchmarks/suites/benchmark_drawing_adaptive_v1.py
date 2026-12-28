#!/usr/bin/env python3
"""Benchmark adaptive Drawing and the experimental NCE hybrid selector.

The selector compares direct NCE payload size with:
    4-byte intermediate length + best_existing_NCE_codec(DRW1)
No .nce archive or codec ID is changed. tracemalloc values cover Python-managed
allocations only; they are not process RSS and do not include native allocations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nce.experiments import drawing_v1, hybrid_selector_v1
from nce.experiments.math_model_v1 import (CandidateCost, analyze_bytes, choose_candidate, pareto_frontier)
from benchmarks.suites.benchmark_drawing_v1 import _decode_best
from nce_engine_v13 import _compress_chunk_worker


def run_case(name: str, raw: bytes, chunk_size: int) -> dict:
    baseline_bytes = 0
    drawing_candidate_bytes = 0
    selected_bytes = 0
    eligible_chunks = 0
    winning_chunks = 0
    max_python_peak = 0
    baseline_seconds = 0.0
    adaptive_transform_seconds = 0.0
    adaptive_transform_ns = 0
    drawing_inner_seconds = 0.0
    drawing_decode_seconds = 0.0
    budget_size_sums = [0] * (drawing_v1.MAX_ADAPTIVE_RULES + 1)
    selected_rule_counts = [0] * (drawing_v1.MAX_ADAPTIVE_RULES + 1)
    reconstructed = bytearray()
    math_profile_rows = []
    cost_model_rows = []
    chunks = [raw[i:i + chunk_size] for i in range(0, len(raw), chunk_size)] or [b""]

    for block_index, block in enumerate(chunks):
        math_profile_rows.append({"chunk_index": block_index, **analyze_bytes(block)})
        codec_by_payload: dict[tuple[bytes, int], int] = {}
        encode_call_count = 0
        adaptive_report: dict = {}
        encoded_candidates: list[dict] = []
        chunk_adaptive_transform_ns = 0

        def nce_encode(data: bytes) -> bytes:
            nonlocal encode_call_count, baseline_seconds, drawing_inner_seconds
            start_ns = time.perf_counter_ns()
            start = time.perf_counter()
            payload, codec_id, _ = _compress_chunk_worker(data, "native")
            elapsed = time.perf_counter() - start
            elapsed_ns = time.perf_counter_ns() - start_ns
            encoded_candidates.append({"payload": payload, "size": len(data), "codec_id": codec_id, "encode_ns": elapsed_ns})
            if encode_call_count == 0:
                baseline_seconds += elapsed
            else:
                drawing_inner_seconds += elapsed
            encode_call_count += 1
            codec_by_payload[(payload, len(data))] = codec_id
            return payload

        def adaptive_drawing_encode(data: bytes) -> bytes | None:
            nonlocal adaptive_transform_seconds, adaptive_transform_ns, adaptive_report, chunk_adaptive_transform_ns
            start_ns = time.perf_counter_ns()
            start = time.perf_counter()
            transformed, adaptive_report = drawing_v1.encode_adaptive(data)
            adaptive_transform_seconds += time.perf_counter() - start
            transform_elapsed_ns = time.perf_counter_ns() - start_ns
            adaptive_transform_ns += transform_elapsed_ns
            chunk_adaptive_transform_ns += transform_elapsed_ns
            return transformed

        tracemalloc.start()
        tracemalloc.reset_peak()
        selection = hybrid_selector_v1.select_chunk(
            block,
            nce_encode,
            drawing_encode=adaptive_drawing_encode,
            drawing_overhead_bytes=4,
        )
        _, python_peak = tracemalloc.get_traced_memory()
        max_python_peak = max(max_python_peak, python_peak)
        tracemalloc.stop()

        baseline_bytes += 0  # direct size is included in selector metadata below
        baseline_bytes += selection.baseline_payload_bytes
        selected_bytes += selection.selected_payload_bytes
        if selection.drawing_candidate_bytes is not None:
            eligible_chunks += 1
            drawing_candidate_bytes += selection.drawing_candidate_bytes
            for row in adaptive_report.get("candidates", []):
                budget_size_sums[row["rule_budget"]] += row["encoded_bytes"]
        if selection.drawing_selected:
            winning_chunks += 1
            selected_rule_counts[adaptive_report["selected_rule_count"]] += 1

        def nce_decode(payload: bytes, expected_size: int) -> bytes:
            codec_id = codec_by_payload.get((payload, expected_size))
            if codec_id is None:
                raise SystemExit("missing codec identifier for benchmark payload")
            return _decode_best(payload, codec_id, expected_size)

        direct_entry = encoded_candidates[0]
        decode_start = time.perf_counter_ns()
        direct_restored = nce_decode(direct_entry["payload"], len(block))
        direct_decode_ns = time.perf_counter_ns() - decode_start
        if direct_restored != block:
            raise SystemExit(f"direct NCE round-trip mismatch: {name}")
        candidate_costs = [CandidateCost(
            name="NCE", payload_bytes=selection.baseline_payload_bytes,
            encode_ns=direct_entry["encode_ns"], decode_ns=direct_decode_ns,
            peak_memory_bytes=python_peak, exact_roundtrip=True, complexity_rank=0,
        )]
        drawing_decode_ns = 0
        if selection.drawing_candidate_bytes is not None:
            inner_entry = encoded_candidates[1]
            intermediate_size = adaptive_report["selected_bytes"]
            decode_start = time.perf_counter_ns()
            intermediate = nce_decode(inner_entry["payload"], intermediate_size)
            drawing_restored = drawing_v1.decode(intermediate, len(block))
            drawing_decode_ns = time.perf_counter_ns() - decode_start
            if drawing_restored != block:
                raise SystemExit(f"Drawing + NCE round-trip mismatch: {name}")
            candidate_costs.append(CandidateCost(
                name="Drawing+NCE", payload_bytes=selection.drawing_candidate_bytes,
                encode_ns=chunk_adaptive_transform_ns + inner_entry["encode_ns"],
                decode_ns=drawing_decode_ns, peak_memory_bytes=python_peak,
                exact_roundtrip=True, complexity_rank=1,
            ))
            if selection.drawing_selected:
                drawing_decode_seconds += drawing_decode_ns / 1_000_000_000

        frontier_names = [item.name for item in pareto_frontier(candidate_costs)]
        math_preferred = choose_candidate(candidate_costs)
        cost_model_rows.append({
            "chunk_index": block_index,
            "pareto_frontier_candidates": frontier_names,
            "mathematical_preference": math_preferred.name,
            "selector_choice": "Drawing+NCE" if selection.drawing_selected else "NCE",
            "preference_matches_selector": math_preferred.name == ("Drawing+NCE" if selection.drawing_selected else "NCE"),
            "candidate_costs": [{
                "name": item.name, "payload_bytes": item.payload_bytes,
                "encode_ns": item.encode_ns, "decode_ns": item.decode_ns,
                "peak_memory_bytes_upper_bound": item.peak_memory_bytes,
            } for item in candidate_costs],
        })
        restored = drawing_restored if selection.drawing_selected else direct_restored
        if restored != block:
            raise SystemExit(f"hybrid selected-output round-trip mismatch: {name}")
        reconstructed.extend(restored)

    if bytes(reconstructed) != raw:
        raise SystemExit(f"hybrid selected-output mismatch: {name}")

    saved_bytes = baseline_bytes - selected_bytes
    return {
        "corpus": name,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "raw_bytes": len(raw),
        "chunk_size": chunk_size,
        "chunks": len(chunks),
        "eligible_drawing_chunks": eligible_chunks,
        "drawing_winning_chunks": winning_chunks,
        "baseline_payload_bytes": baseline_bytes,
        "drawing_candidate_payload_bytes": drawing_candidate_bytes,
        "selected_payload_bytes": selected_bytes,
        "additional_saved_bytes": saved_bytes,
        "additional_saved_percent": round(saved_bytes * 100 / baseline_bytes, 4) if baseline_bytes else 0.0,
        "exact_roundtrip": True,
        "math_profile_by_chunk": math_profile_rows,
        "cost_model_by_chunk": cost_model_rows,
        "adaptive_rule_budget_size_sums": budget_size_sums,
        "selected_rule_count_distribution": selected_rule_counts,
        "max_python_tracemalloc_peak_bytes_per_chunk": max_python_peak,
        "timings_seconds": {
            "direct_nce_encode_sum": round(baseline_seconds, 6),
            "adaptive_drawing_transform_sum": round(adaptive_transform_seconds, 6),
            "drawing_inner_nce_encode_sum": round(drawing_inner_seconds, 6),
            "drawing_decode_sum": round(drawing_decode_seconds, 6),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--chunk-sizes", default="65536,262144,1048576")
    parser.add_argument("--include-generated", action="store_true")
    parser.add_argument("--generated-only", action="store_true")
    parser.add_argument("--self-test", action="store_true", help="include a deterministic repeated-text fixture")
    args = parser.parse_args()

    try:
        chunk_sizes = sorted({int(value) for value in args.chunk_sizes.split(",")})
    except ValueError as exc:
        parser.error(f"invalid --chunk-sizes: {exc}")
    if not chunk_sizes or any(size <= 0 or size > drawing_v1.MAX_RAW_BYTES for size in chunk_sizes):
        parser.error(f"chunk sizes must be between 1 and {drawing_v1.MAX_RAW_BYTES}")

    root = args.root.resolve()
    corpora: list[tuple[str, bytes]] = []
    if not args.generated_only:
        sample = (
            "aku suka susu di meja. Di meja diletakkan susu putih. "
            "Aku meminum susu tersebut di gelas. Di gelas ada sebuah tanda "
            "yang bergambar meja\n"
        ).encode("utf-8")
        corpora.append(("user_drawing_example", sample))
        docs = (
            "README_ID.md", "README.md", "CHANGELOG.md", "VERSIONS.md",
            "docs/architecture/NCE_V13_COMPRESSION_DESIGN_ID.md",
            "docs/reports/NCE_V14_BENCHMARK_REPORT_ID.md",
        )
        for relative in docs:
            source = root / relative
            if source.is_file():
                corpora.append((relative, source.read_bytes()))

    if args.include_generated or args.generated_only:
        corpus_dir = root / "corpus"
        if corpus_dir.is_dir():
            for source in sorted(corpus_dir.iterdir()):
                if source.is_file():
                    corpora.append((f"corpus/{source.name}", source.read_bytes()))

    if args.self_test:
        line = (
            b'{"topic":"susu","location":"meja","note":"aku suka susu di meja"}\n'
            b"Catatan ini mengulang struktur yang sama untuk menguji grammar.\n"
        )
        corpora.append(("self_test_repeated_text", (line * 48)[:8192]))

    rows = []
    for name, data in corpora:
        for chunk_size in chunk_sizes:
            rows.append(run_case(name, data, chunk_size))

    report = {
        "experiment": "Drawing adaptive grammar budget + NCE hybrid selector",
        "version": 1,
        "math_model": "Empirical H0/H1 and byte-pattern profiles are diagnostic only; exact payload-size selection remains authoritative.",
        "grammar_search": {
            "minimum_rules": 0,
            "maximum_rules": drawing_v1.MAX_ADAPTIVE_RULES,
            "selection": "smallest complete DRW1 byte stream; ties prefer fewer rules",
        },
        "hybrid_selection": (
            "Use Drawing only when the selector's complete estimated candidate "
            "(4-byte DRW1 length + inner NCE payload) is strictly smaller than direct NCE."
        ),
        "memory_note": "tracemalloc reports Python-managed peak allocations only; process/native RSS is not measured.",
        "chunk_sizes": chunk_sizes,
        "rows": rows,
        "summary": {
            "cases": len(rows),
            "exact_roundtrips": sum(row["exact_roundtrip"] for row in rows),
            "drawing_winning_cases": sum(row["drawing_winning_chunks"] > 0 for row in rows),
            "total_winning_chunks": sum(row["drawing_winning_chunks"] for row in rows),
        },
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    print(serialized)
    target = args.output or (root / "benchmarks" / "results" / "drawing_adaptive_v1.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(serialized + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Compare exact mathematical transforms and Drawing before existing NCE codecs.

Candidates: direct NCE, first/second modular differences + NCE, and adaptive
Drawing + NCE. Every eligible candidate is decoded and byte-compared to source.
The archive writer and .nce format are not changed by this benchmark.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nce.experiments import drawing_v1, math_delta_v1, context_predictor_transform_v1
from nce.experiments.math_model_v1 import CandidateCost, analyze_bytes, choose_candidate, pareto_frontier
from nce.experiments.multi_transform_selector_v1 import (
    TransformSpec, decode_selected, select_chunk,
)
from benchmarks.suites.benchmark_drawing_v1 import _decode_best
from nce_engine_v13 import _compress_chunk_worker


def _make_transform_specs(timings: dict, transform_data: dict, *, context_sweep: bool = False) -> list[TransformSpec]:
    def delta(order: int):
        name = f"Delta{order}"

        def encode(raw: bytes):
            started = time.perf_counter_ns()
            result = math_delta_v1.encode(raw, order=order)
            timings[name] = time.perf_counter_ns() - started
            transform_data[name] = result
            return result

        def decode(data: bytes, size: int):
            return math_delta_v1.decode(data, order=order, expected_size=size)

        return TransformSpec(name, encode, decode, descriptor_bytes=4, complexity_rank=order)

    def drawing_encode(raw: bytes):
        started = time.perf_counter_ns()
        result, report = drawing_v1.encode_adaptive(raw)
        timings["Drawing"] = time.perf_counter_ns() - started
        transform_data["Drawing"] = result
        transform_data["Drawing_report"] = report
        return result

    def drawing_decode(data: bytes, size: int):
        return drawing_v1.decode(data, size)

    def context(order: int, *, min_seen: int | None = None, confidence_pct: int | None = None, name: str | None = None):
        label = name or f"Context{order}"

        def encode(raw: bytes):
            started = time.perf_counter_ns()
            result = context_predictor_transform_v1.encode_with_params(
                raw, order=order, min_seen=min_seen, confidence_pct=confidence_pct
            )
            timings[label] = time.perf_counter_ns() - started
            transform_data[label] = result
            return result

        def decode(data: bytes, size: int):
            return context_predictor_transform_v1.decode_with_params(
                data, order=order, expected_size=size,
                min_seen=min_seen, confidence_pct=confidence_pct,
            )

        # Parameterized predictor streams need additional metadata beyond the
        # four-byte intermediate length; this estimate counts eight bytes total.
        descriptor = 8 if min_seen is not None or confidence_pct is not None else 4
        return TransformSpec(
            label, encode, decode, descriptor_bytes=descriptor,
            complexity_rank=3 + order,
        )

    specs = [
        delta(1),
        delta(2),
        TransformSpec("Drawing", drawing_encode, drawing_decode, descriptor_bytes=4, complexity_rank=3),
        context(1),
        context(2),
    ]
    if context_sweep:
        parameter_grid = (
            (1, 1, 60), (1, 1, 75), (1, 2, 70),
            (1, 2, 90), (1, 4, 80), (1, 4, 95),
            (2, 2, 60), (2, 2, 80), (2, 4, 60),
            (2, 4, 90), (2, 8, 70), (2, 8, 95),
        )
        for order, min_seen, confidence_pct in parameter_grid:
            label = f"Context{order}_m{min_seen}_c{confidence_pct}"
            specs.append(context(
                order, min_seen=min_seen, confidence_pct=confidence_pct, name=label
            ))
    return specs


def run_case(name: str, raw: bytes, chunk_size: int, *, context_sweep: bool = False) -> dict:
    strategy_payload_bytes = Counter()
    strategy_wins = Counter()
    strategy_encode_ns = Counter()
    strategy_decode_ns = Counter()
    cost_rows = []
    math_rows = []
    selected_strategy_counts = Counter()
    baseline_total = 0
    selected_total = 0
    max_python_peak = 0
    chunks = [raw[index:index + chunk_size] for index in range(0, len(raw), chunk_size)] or [b""]
    restored_whole = bytearray()

    for chunk_index, block in enumerate(chunks):
        transform_timings: dict[str, int] = {}
        transform_data: dict[str, bytes | None] = {}
        inner_codec: dict[tuple[bytes, int], int] = {}
        inner_timing: dict[str, int] = {}
        active_name = "NCE"
        encode_records: dict[str, dict] = {}

        specs = _make_transform_specs(transform_timings, transform_data, context_sweep=context_sweep)

        def nce_encode(data: bytes) -> bytes:
            started = time.perf_counter_ns()
            payload, codec_id, _ = _compress_chunk_worker(data, "native")
            elapsed = time.perf_counter_ns() - started
            inner_codec[(payload, len(data))] = codec_id
            if active_name == "NCE":
                encode_records[active_name] = {
                    "payload": payload, "input_size": len(data), "encode_ns": elapsed,
                }
            else:
                encode_records[active_name] = {
                    "payload": payload, "input_size": len(data), "encode_ns": elapsed,
                }
                inner_timing[active_name] = elapsed
            return payload

        def bind_active(spec: TransformSpec) -> TransformSpec:
            original_encode = spec.encode

            def wrapped(raw_block: bytes):
                nonlocal active_name
                active_name = spec.name
                return original_encode(raw_block)

            return TransformSpec(
                spec.name, wrapped, spec.decode, spec.descriptor_bytes, spec.complexity_rank
            )

        specs = [bind_active(spec) for spec in specs]

        tracemalloc.start()
        tracemalloc.reset_peak()
        selection = select_chunk(block, nce_encode, specs)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        max_python_peak = max(max_python_peak, peak)

        def nce_decode(payload: bytes, expected_size: int) -> bytes:
            codec_id = inner_codec.get((payload, expected_size))
            if codec_id is None:
                raise SystemExit("benchmark is missing an inner NCE codec ID")
            return _decode_best(payload, codec_id, expected_size)

        decoder_map = {spec.name: spec.decode for spec in specs}
        candidate_costs: list[CandidateCost] = []
        candidate_outputs = []

        for row in selection.candidates:
            if row.payload_bytes is None:
                continue
            record = encode_records.get(row.name)
            if record is None:
                raise SystemExit(f"missing encoded candidate record: {row.name}")
            if row.name == "NCE":
                decode_started = time.perf_counter_ns()
                restored = nce_decode(record["payload"], len(block))
                decode_elapsed = time.perf_counter_ns() - decode_started
                encode_elapsed = record["encode_ns"]
            else:
                transform_bytes = transform_data[row.name]
                if transform_bytes is None:
                    raise SystemExit(f"missing transform bytes: {row.name}")
                decode_started = time.perf_counter_ns()
                intermediate = nce_decode(record["payload"], len(transform_bytes))
                restored = decoder_map[row.name](intermediate, len(block))
                decode_elapsed = time.perf_counter_ns() - decode_started
                encode_elapsed = transform_timings[row.name] + record["encode_ns"]

            if restored != block:
                raise SystemExit(f"candidate failed exact round-trip: {name}/{row.name}")
            strategy_payload_bytes[row.name] += row.payload_bytes
            strategy_encode_ns[row.name] += encode_elapsed
            strategy_decode_ns[row.name] += decode_elapsed
            candidate_costs.append(CandidateCost(
                name=row.name,
                payload_bytes=row.payload_bytes,
                encode_ns=encode_elapsed,
                decode_ns=decode_elapsed,
                peak_memory_bytes=peak,
                exact_roundtrip=True,
                complexity_rank=0 if row.name == "NCE" else next(
                    spec.complexity_rank for spec in specs if spec.name == row.name
                ),
            ))
            candidate_outputs.append(row.name)

        selected = decode_selected(selection, nce_decode, decoder_map)
        if selected != block:
            raise SystemExit(f"selected candidate failed exact round-trip: {name}")
        restored_whole.extend(selected)

        baseline_row = next(row for row in selection.candidates if row.name == "NCE")
        baseline_total += baseline_row.payload_bytes or 0
        selected_total += selection.selected_payload_bytes
        selected_strategy_counts[selection.strategy] += 1
        strategy_wins[selection.strategy] += 1
        for row in selection.candidates:
            if row.selected:
                if row.name != selection.strategy:
                    raise SystemExit("candidate selected flag disagrees with chosen strategy")

        frontier = pareto_frontier(candidate_costs)
        mathematical_choice = choose_candidate(candidate_costs)
        cost_rows.append({
            "chunk_index": chunk_index,
            "frontier": [item.name for item in frontier],
            "mathematical_choice": mathematical_choice.name,
            "size_selector_choice": selection.strategy,
            "choice_matches": mathematical_choice.name == selection.strategy,
            "candidates": [{
                "name": item.name,
                "payload_bytes": item.payload_bytes,
                "encode_ns": item.encode_ns,
                "decode_ns": item.decode_ns,
                "peak_python_memory_upper_bound": item.peak_memory_bytes,
            } for item in candidate_costs],
        })
        math_rows.append({"chunk_index": chunk_index, **analyze_bytes(block)})

    if bytes(restored_whole) != raw:
        raise SystemExit(f"file-level round-trip mismatch: {name}")

    return {
        "corpus": name,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "raw_bytes": len(raw),
        "chunk_size": chunk_size,
        "chunks": len(chunks),
        "baseline_nce_payload_bytes": baseline_total,
        "selected_payload_bytes": selected_total,
        "extra_saved_bytes_vs_direct_nce": baseline_total - selected_total,
        "extra_saved_percent_vs_direct_nce": round(
            100 * (baseline_total - selected_total) / baseline_total, 4
        ) if baseline_total else 0.0,
        "selected_strategy_counts": dict(sorted(selected_strategy_counts.items())),
        "candidate_payload_bytes_sums": dict(sorted(strategy_payload_bytes.items())),
        "candidate_encode_ns_sums": dict(sorted(strategy_encode_ns.items())),
        "candidate_decode_ns_sums": dict(sorted(strategy_decode_ns.items())),
        "max_python_tracemalloc_peak_per_chunk": max_python_peak,
        "cost_model_by_chunk": cost_rows,
        "math_profile_by_chunk": math_rows,
        "all_candidates_exact_roundtrip": True,
    }


def _corpora(root: Path, include_generated: bool, generated_only: bool, self_test: bool, large_self_test: bool):
    rows: list[tuple[str, bytes]] = []
    if not generated_only:
        for relative in (
            "README_ID.md", "README.md", "CHANGELOG.md", "VERSIONS.md",
            "docs/architecture/NCE_V13_COMPRESSION_DESIGN_ID.md",
            "docs/reports/NCE_V14_BENCHMARK_REPORT_ID.md",
        ):
            source = root / relative
            if source.is_file():
                rows.append((relative, source.read_bytes()))
    if self_test:
        rows.append(("self_test_arithmetic_sequence", bytes(
            (19 + index * 73) & 0xFF for index in range(32768)
        )))
        rows.append(("self_test_quadratic_sequence", bytes(
            (3 * index * index + 7 * index + 9) & 0xFF for index in range(32768)
        )))
        rows.append(("self_test_repeated_text", (
            "kalimat yang sama berulang dengan struktur yang sama. " * 700
        ).encode("utf-8")))
        rng = random.Random(20261228)
        rows.append(("self_test_deterministic_random", bytes(rng.randrange(256) for _ in range(32768))))
    if large_self_test:
        size = 256 * 1024
        rows.append(("large_self_test_arithmetic_sequence", bytes(
            (19 + index * 73) & 0xFF for index in range(size)
        )))
        rows.append(("large_self_test_quadratic_sequence", bytes(
            (3 * index * index + 7 * index + 9) & 0xFF for index in range(size)
        )))
        sentence = b"kalimat berulang dengan struktur data yang sama untuk pengujian kompresi lossless.\\n"
        rows.append(("large_self_test_repeated_text", (sentence * (size // len(sentence) + 1))[:size]))
        rng_large = random.Random(20261228)
        rows.append(("large_self_test_deterministic_random", bytes(
            rng_large.randrange(256) for _ in range(size)
        )))
    if include_generated or generated_only:
        corpus_dir = root / "corpus"
        if corpus_dir.is_dir():
            for source in sorted(corpus_dir.iterdir()):
                if source.is_file():
                    rows.append((f"corpus/{source.name}", source.read_bytes()))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--chunk-sizes", default="65536,262144,1048576")
    parser.add_argument("--include-generated", action="store_true")
    parser.add_argument("--generated-only", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--large-self-test", action="store_true", help="include 256 KiB deterministic test corpora")
    parser.add_argument("--context-sweep", action="store_true", help="test a bounded order-1/order-2 parameter grid")
    args = parser.parse_args()

    try:
        chunk_sizes = sorted({int(item) for item in args.chunk_sizes.split(",")})
    except ValueError as exc:
        parser.error(f"invalid chunk size list: {exc}")
    if not chunk_sizes or any(size <= 0 or size > math_delta_v1.MAX_RAW_BYTES for size in chunk_sizes):
        parser.error(f"chunk sizes must be between 1 and {math_delta_v1.MAX_RAW_BYTES}")

    corpora = _corpora(args.root.resolve(), args.include_generated, args.generated_only, args.self_test, args.large_self_test)
    rows = [
        run_case(name, raw, chunk_size, context_sweep=args.context_sweep)
        for name, raw in corpora
        for chunk_size in chunk_sizes
    ]
    report = {
        "experiment": "NCE multi-transform selector: Delta + Drawing + context predictors + native NCE",
        "version": 1,
        "candidate_policy": "Select the smallest complete payload; direct NCE wins exact ties.",
        "transforms": {
            "Delta1": "First modular finite difference over Z/256Z.",
            "Delta2": "Second modular finite difference over Z/256Z.",
            "Drawing": "Adaptive reversible surface-token and grammar transform.",
            "Context1": "Online order-1 XOR predictor with a 1 MiB input cap.",
            "Context2": "Online order-2 XOR predictor with a 64 KiB input cap due to dictionary memory growth.",
            "context_sweep": "Optional bounded grid of min_seen/confidence thresholds; parameterized candidates include 8 descriptor bytes in the cost model.",
        },
        "base_descriptor_overhead_bytes": 4,
        "parameterized_context_descriptor_overhead_bytes": 8,
        "memory_note": "tracemalloc is a Python allocation upper bound for the combined candidate search, not process RSS or native allocator usage.",
        "chunk_sizes": chunk_sizes,
        "corpora": len(corpora),
        "cases": len(rows),
        "rows": rows,
        "summary": {
            "exact_roundtrip_cases": sum(row["all_candidates_exact_roundtrip"] for row in rows),
            "strategy_wins": dict(sorted(Counter(
                name for row in rows for name, count in row["selected_strategy_counts"].items()
                for _ in range(count)
            ).items())),
        },
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    print(serialized)
    target = args.output or (ROOT / "benchmarks" / "results" / "math_transforms_v1.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(serialized + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

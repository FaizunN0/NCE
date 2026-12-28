#!/usr/bin/env python3
"""Compare exact mathematical transforms and Drawing before existing NCE codecs.

Candidates: direct NCE, first/second modular differences + NCE, and adaptive
Drawing + NCE. Every eligible candidate is decoded and byte-compared to source.
The archive writer and .nce format are not changed by this benchmark.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import random
import sys
import time
import tracemalloc
try:
    import resource
except ImportError:  # Windows
    resource = None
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


def _make_transform_specs(timings: dict, *, context_sweep: bool = False) -> list[TransformSpec]:
    def delta(order: int):
        name = f"Delta{order}"

        def encode(raw: bytes):
            started = time.perf_counter_ns()
            result = math_delta_v1.encode(raw, order=order)
            timings[name] = time.perf_counter_ns() - started
            return result

        def decode(data: bytes, size: int):
            return math_delta_v1.decode(data, order=order, expected_size=size)

        return TransformSpec(name, encode, decode, descriptor_bytes=4, complexity_rank=order)

    def drawing_encode(raw: bytes):
        started = time.perf_counter_ns()
        result, report = drawing_v1.encode_adaptive(raw)
        timings["Drawing"] = time.perf_counter_ns() - started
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
    """Benchmark transforms without retaining every chunk or decoded file copy.

    Selection evaluates candidates sequentially. The verification pass then
    re-encodes and decodes one candidate at a time, so peak memory is not
    inflated by a list of all transformed buffers and encoded payloads.
    """
    strategy_payload_bytes = Counter()
    strategy_wins = Counter()
    strategy_encode_ns = Counter()
    strategy_decode_ns = Counter()
    candidate_codec_counts: dict[str, Counter] = {}
    selected_codec_counts = Counter()
    cost_rows = []
    math_rows = []
    selected_strategy_counts = Counter()
    baseline_total = 0
    selected_total = 0
    max_python_peak = 0
    restored_digest = hashlib.sha256()
    restored_bytes = 0
    chunk_count = 0
    gc_collected_objects = 0
    gc_manual_collections = 0
    gc_start_stats = gc.get_stats()
    gc_thresholds = gc.get_threshold()

    offsets = range(0, len(raw), chunk_size) if raw else (0,)
    for chunk_index, offset in enumerate(offsets):
        block = raw[offset:offset + chunk_size]
        chunk_count += 1
        transform_timings: dict[str, int] = {}
        first_pass: dict[str, dict[str, int]] = {}
        active_name = "NCE"
        specs = _make_transform_specs(transform_timings, context_sweep=context_sweep)

        def nce_encode(data: bytes) -> bytes:
            started = time.perf_counter_ns()
            payload, codec_id, _ = _compress_chunk_worker(data, "native")
            elapsed = time.perf_counter_ns() - started
            first_pass[active_name] = {
                "payload_bytes": len(payload),
                "codec_id": codec_id,
                "encode_ns": elapsed,
            }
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
        try:
            tracemalloc.reset_peak()
            selection = select_chunk(block, nce_encode, specs)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        max_python_peak = max(max_python_peak, peak)
        first_transform_timings = dict(transform_timings)
        spec_by_name = {spec.name: spec for spec in specs}
        decoder_map = {spec.name: spec.decode for spec in specs}
        candidate_costs: list[CandidateCost] = []
        selected_codec_id: int | None = None
        selected_payload_check: bytes | None = None

        for row in selection.candidates:
            if row.payload_bytes is None:
                continue

            # Rebuild only this candidate for validation, then release it before
            # moving to the next one. This avoids retaining all nested payloads.
            if row.name == "NCE":
                payload, codec_id, _ = _compress_chunk_worker(block, "native")
                transform_encode_ns = 0
                intermediate_size = len(block)
                descriptor_bytes = 0
                encode_elapsed = first_pass["NCE"]["encode_ns"]
            else:
                spec = spec_by_name.get(row.name)
                if spec is None:
                    raise SystemExit(f"missing transform specification: {row.name}")
                transformed = spec.encode(block)
                if transformed is None:
                    raise SystemExit(f"candidate became ineligible during verification: {row.name}")
                if len(transformed) != row.transform_bytes:
                    raise SystemExit(f"candidate transform size changed during verification: {row.name}")
                intermediate_size = len(transformed)
                payload, codec_id, _ = _compress_chunk_worker(transformed, "native")
                transform_encode_ns = first_transform_timings[row.name]
                descriptor_bytes = row.descriptor_bytes
                encode_elapsed = transform_encode_ns + first_pass[row.name]["encode_ns"]

            if len(payload) + descriptor_bytes != row.payload_bytes:
                raise SystemExit(f"candidate payload size changed during verification: {row.name}")

            decode_started = time.perf_counter_ns()
            intermediate = _decode_best(payload, codec_id, intermediate_size)
            if row.name == "NCE":
                restored = intermediate
            else:
                restored = decoder_map[row.name](intermediate, len(block))
            decode_elapsed = time.perf_counter_ns() - decode_started

            if restored != block:
                raise SystemExit(f"candidate failed exact round-trip: {name}/{row.name}")

            strategy_payload_bytes[row.name] += row.payload_bytes
            strategy_encode_ns[row.name] += encode_elapsed
            strategy_decode_ns[row.name] += decode_elapsed
            codec_counts = candidate_codec_counts.setdefault(row.name, Counter())
            codec_counts[str(codec_id)] += 1
            candidate_costs.append(CandidateCost(
                name=row.name,
                payload_bytes=row.payload_bytes,
                encode_ns=encode_elapsed,
                decode_ns=decode_elapsed,
                peak_memory_bytes=peak,
                exact_roundtrip=True,
                complexity_rank=0 if row.name == "NCE" else spec_by_name[row.name].complexity_rank,
            ))

            if row.name == selection.strategy:
                selected_codec_id = codec_id
                selected_payload_check = payload

            # Ensure the only live verification buffers are for this candidate.
            del payload, intermediate, restored
            if row.name != "NCE":
                del transformed

        if selected_codec_id is None or selected_payload_check is None:
            raise SystemExit("selected Hybrid candidate was not reconstructed")

        if selection.payload != selected_payload_check:
            raise SystemExit("selector payload differs from re-created selected candidate")

        def selected_nce_decode(payload: bytes, expected_size: int) -> bytes:
            if payload != selected_payload_check:
                raise SystemExit("unexpected payload requested by selected decoder")
            return _decode_best(payload, selected_codec_id, expected_size)

        selected = decode_selected(selection, selected_nce_decode, decoder_map)
        if selected != block:
            raise SystemExit(f"selected candidate failed exact round-trip: {name}")
        restored_digest.update(selected)
        restored_bytes += len(selected)
        del selected

        baseline_row = next(row for row in selection.candidates if row.name == "NCE")
        baseline_total += baseline_row.payload_bytes or 0
        selected_total += selection.selected_payload_bytes
        selected_strategy_counts[selection.strategy] += 1
        strategy_wins[selection.strategy] += 1
        selected_codec_counts[str(selected_codec_id)] += 1
        for row in selection.candidates:
            if row.selected and row.name != selection.strategy:
                raise SystemExit("candidate selected flag disagrees with chosen strategy")

        frontier = pareto_frontier(candidate_costs)
        mathematical_choice = choose_candidate(candidate_costs)
        cost_rows.append({
            "chunk_index": chunk_index,
            "frontier": [item.name for item in frontier],
            "mathematical_choice": mathematical_choice.name,
            "size_selector_choice": selection.strategy,
            "choice_matches": mathematical_choice.name == selection.strategy,
            "selected_inner_codec_id": selected_codec_id,
            "candidates": [{
                "name": item.name,
                "payload_bytes": item.payload_bytes,
                "encode_ns": item.encode_ns,
                "decode_ns": item.decode_ns,
                "peak_python_memory_upper_bound": item.peak_memory_bytes,
            } for item in candidate_costs],
        })
        math_rows.append({"chunk_index": chunk_index, **analyze_bytes(block)})

        # Python's refcounting releases non-cyclic byte buffers when their
        # references disappear. Only run an explicit generation-0 collection
        # at chunk boundaries when the GC threshold indicates cyclic pressure.
        if gc.get_count()[0] >= gc_thresholds[0]:
            gc_collected_objects += gc.collect(0)
            gc_manual_collections += 1
        del block, selection, specs, spec_by_name, decoder_map, candidate_costs
        del first_pass, transform_timings, first_transform_timings, candidate_costs

    if restored_bytes != len(raw) or restored_digest.digest() != hashlib.sha256(raw).digest():
        raise SystemExit(f"file-level round-trip digest mismatch: {name}")

    gc_end_stats = gc.get_stats()
    gc_generation_stats = [
        {
            "generation": generation,
            "collections": gc_end_stats[generation]["collections"] - gc_start_stats[generation]["collections"],
            "collected": gc_end_stats[generation]["collected"] - gc_start_stats[generation]["collected"],
            "uncollectable": gc_end_stats[generation]["uncollectable"] - gc_start_stats[generation]["uncollectable"],
        }
        for generation in range(min(len(gc_start_stats), len(gc_end_stats)))
    ]

    return {
        "corpus": name,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "raw_bytes": len(raw),
        "chunk_size": chunk_size,
        "chunks": chunk_count,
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
        "candidate_inner_codec_counts": {
            name: dict(sorted(counts.items())) for name, counts in sorted(candidate_codec_counts.items())
        },
        "selected_inner_codec_counts": dict(sorted(selected_codec_counts.items())),
        "max_python_tracemalloc_peak_per_chunk": max_python_peak,
        "gc": {
            "enabled": gc.isenabled(),
            "thresholds": list(gc_thresholds),
            "manual_generation0_collections": gc_manual_collections,
            "manual_collected_objects": gc_collected_objects,
            "generation_stats_delta": gc_generation_stats,
            "policy": "No forced full collection per chunk; generation-0 collection only when the threshold is reached after candidate buffers have been released.",
        },
        "cost_model_by_chunk": cost_rows,
        "math_profile_by_chunk": math_rows,
        "all_candidates_exact_roundtrip": True,
    }


def _structured_text_corpora() -> list[tuple[str, bytes]]:
    """Deterministic, authored text shapes; generated data is not an external natural corpus."""
    rows: list[tuple[str, bytes]] = []

    subjects = ("siswa", "guru", "petugas perpustakaan", "panitia kelas", "warga sekolah")
    activities = ("membaca laporan", "menata dokumen", "mencatat hasil diskusi", "menyiapkan kegiatan", "memeriksa data")
    places = ("ruang kelas", "perpustakaan", "halaman sekolah", "laboratorium", "ruang pertemuan")
    outcomes = ("lebih mudah diperiksa", "dapat dibagikan kembali", "tersimpan secara teratur", "bisa dibandingkan", "tetap utuh")
    indonesian = []
    for i in range(320):
        who = subjects[i % len(subjects)]
        what = activities[(i * 3 + 1) % len(activities)]
        where = places[(i * 7 + 2) % len(places)]
        outcome = outcomes[(i * 11 + 3) % len(outcomes)]
        indonesian.append(
            f"Pada kegiatan ke-{i + 1}, {who} bertugas untuk {what} di {where}. "
            f"Catatan diperiksa bersama agar hasilnya {outcome}. "
            f"Nomor dokumen: {1000 + i}; status: {'selesai' if i % 4 else 'perlu tinjauan'}.\n"
        )
    rows.append(("structured_id_indonesian_prose", "".join(indonesian).encode("utf-8")))

    english = []
    for i in range(260):
        english.append(
            f"Record {i + 1}: the research team reviewed a document from section {(i % 13) + 1}. "
            f"The observation was checked against the previous entry, and the result was stored "
            f"with reference ID R-{(i * 17) % 997:04d}. The note remains available for later review.\n"
        )
    rows.append(("structured_en_prose", "".join(english).encode("utf-8")))

    jsonl = []
    for i in range(240):
        item = {
            "id": i + 1,
            "name": f"Dokumen-{i + 1:04d}",
            "category": ("laporan", "catatan", "arsip", "ringkasan")[i % 4],
            "owner": subjects[(i * 3) % len(subjects)],
            "status": ("baru", "ditinjau", "selesai")[i % 3],
            "tags": ["nce", "lossless", f"kelompok-{i % 9}"],
            "score": round(((i * 37) % 1000) / 1000, 3),
            "active": i % 7 != 0,
        }
        jsonl.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
    rows.append(("structured_jsonl_records", ("\n".join(jsonl) + "\n").encode("utf-8")))

    csv_rows = ["id,tanggal,kategori,pemilik,status,keterangan"]
    for i in range(300):
        csv_rows.append(
            f"{i + 1},2026-{(i % 12) + 1:02d}-{(i % 27) + 1:02d},"
            f"{('laporan','catatan','arsip')[i % 3]},{subjects[i % len(subjects)]},"
            f"{('baru','ditinjau','selesai')[i % 3]},"
            f"pemeriksaan berkas nomor {i + 1} selesai"
        )
    rows.append(("structured_csv_table", ("\n".join(csv_rows) + "\n").encode("utf-8")))

    source_lines = ['"""Generated Python source corpus for compression testing."""', ""]
    for i in range(120):
        source_lines.extend([
            f"def process_record_{i:03d}(record: dict) -> dict:",
            f'    """Validate record group {i % 11} and preserve its original values."""',
            '    result = dict(record)',
            f'    result["group"] = {i % 11}',
            f'    result["reference"] = "NCE-{i:04d}"',
            '    result["valid"] = bool(result.get("name"))',
            '    return result',
            "",
        ])
    rows.append(("structured_python_source", ("\n".join(source_lines) + "\n").encode("utf-8")))

    log_rows = []
    levels = ("INFO", "DEBUG", "WARNING", "INFO", "INFO", "ERROR")
    components = ("reader", "writer", "selector", "manifest", "decoder")
    for i in range(420):
        log_rows.append(
            f"2026-12-{(i % 28) + 1:02d}T{(i % 24):02d}:{(i * 7) % 60:02d}:{(i * 13) % 60:02d}Z "
            f"{levels[i % len(levels)]} [{components[(i * 5) % len(components)]}] "
            f"job={i + 1:05d} chunk={(i * 19) % 2048:04d} "
            f"status={'ok' if i % 9 else 'retry'} elapsed_ms={(i * 23) % 800} "
            f"message=integrity check completed for source entry {i + 1}"
        )
    rows.append(("structured_log_records", ("\n".join(log_rows) + "\n").encode("utf-8")))

    unicode_lines = []
    phrases = (
        "Bahasa Indonesia: pengarsipan data harus tetap utuh.",
        "日本語の文章と記号を含むテキストです。",
        "Español: información, compresión y reconstrucción exacta.",
        "中文文本用于测试多字节 UTF-8 编码。",
        "Emoji dan simbol: ✓ ★ → λ ∑ café naïve.",
        "Aksara Jawa: ꦧꦱꦗꦮ",
    )
    for i in range(210):
        unicode_lines.append(f"[{i:04d}] {phrases[i % len(phrases)]} Ref={i * 31:06d}")
    rows.append(("structured_multilingual_utf8", ("\n".join(unicode_lines) + "\n").encode("utf-8")))

    markdown = []
    for i in range(100):
        markdown.extend([
            f"## Catatan pengujian {i + 1}",
            "",
            f"Status: **{'berhasil' if i % 5 else 'perlu pemeriksaan'}**.",
            "",
            "| Komponen | Nilai | Keterangan |",
            "|---|---:|---|",
            f"| chunk-{i:03d} | {(i * 29) % 4096} | pengukuran deterministik |",
            "",
            f"- Input: `data/{i:04d}.txt`",
            f"- Hash: `sha256:{(i * 2654435761) & 0xFFFFFFFF:08x}`",
            "- Hasil diverifikasi terhadap byte sumber.",
            "",
        ])
    rows.append(("structured_markdown_notes", ("\n".join(markdown) + "\n").encode("utf-8")))
    return rows


def _process_peak_rss_bytes() -> int | None:
    """Return process high-water RSS, including native allocations, when available."""
    if resource is None:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux and most BSDs report KiB; macOS reports bytes.
    return int(peak if sys.platform == "darwin" else peak * 1024)


def _corpora(root: Path, include_generated: bool, generated_only: bool, self_test: bool, large_self_test: bool, structured_text_self_test: bool):
    rows: list[tuple[str, bytes]] = []
    if not generated_only:
        for relative in (
            "README_ID.md", "README.md", "CHANGELOG.md", "VERSIONS.md",
            "docs/architecture/ENGINE_API_CONTRACT_V14.md",
            "docs/architecture/NCE_TEXT_WORKSPACE_ARCHITECTURE_ID.md",
            "docs/format/NCE_WORKSPACE_ENGINE_CONTRACT_V1_ID.md",
            "docs/research/NCE_MATH_MODEL_LOSSLESS_V1_ID.md",
            "docs/research/NCE_MATH_TRANSFORMS_V1_ID.md",
            "docs/benchmarks/CORPUS_PROVENANCE_ID.md",
            "nce/experiments/drawing_v1.py",
            "nce/experiments/math_delta_v1.py",
            "nce/experiments/multi_transform_selector_v1.py",
            "nce/experiments/context_predictor_transform_v1.py",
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
    if structured_text_self_test:
        rows.extend(_structured_text_corpora())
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
    parser.add_argument("--structured-text-self-test", action="store_true", help="include deterministic Indonesian/English/JSONL/CSV/code/log/Unicode/Markdown corpora")
    args = parser.parse_args()

    try:
        chunk_sizes = sorted({int(item) for item in args.chunk_sizes.split(",")})
    except ValueError as exc:
        parser.error(f"invalid chunk size list: {exc}")
    if not chunk_sizes or any(size <= 0 or size > math_delta_v1.MAX_RAW_BYTES for size in chunk_sizes):
        parser.error(f"chunk sizes must be between 1 and {math_delta_v1.MAX_RAW_BYTES}")

    corpora = _corpora(args.root.resolve(), args.include_generated, args.generated_only, args.self_test, args.large_self_test, args.structured_text_self_test)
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
        "memory_note": "Per-chunk tracemalloc peak covers Python allocations during combined candidate search. process_peak_rss_bytes includes Python and native allocations but is a whole-process high-water mark across all corpus cases, not per-candidate RSS.",
        "process_peak_rss_bytes": _process_peak_rss_bytes(),
        "chunk_sizes": chunk_sizes,
        "corpora": len(corpora),
        "corpus_provenance": "Repository-authored Markdown/source files plus deterministic generated structured-text fixtures; not an independent licensed natural-language benchmark corpus.",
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

#!/usr/bin/env python3
"""Compare Drawing-v1 + existing NCE codec candidates against direct NCE.

No source/archive format is modified. The Drawing candidate is measured as an
experimental nested payload: u32(intermediate_size) + best_existing_NCE_codec(DRW1).
The enclosing NCE chunk header is identical, so Drawing must beat the direct
best codec to win.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nce.experiments import drawing_v1
from nce_engine_v13 import (
    CODEC_RAW, CODEC_LZSS, CODEC_LZ_HUFFMAN, CODEC_WORD_LZ_HUFFMAN,
    CODEC_BMTF_LZ_HUFFMAN, CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN,
    _compress_chunk_worker, _lzss_decompress_backend, _lzhf_decompress_backend,
)


def _decode_best(payload: bytes, codec_id: int, expected_size: int) -> bytes:
    if codec_id == CODEC_RAW:
        return payload
    if codec_id == CODEC_LZSS:
        return _lzss_decompress_backend(payload, expected_size, "native")
    if codec_id == CODEC_LZ_HUFFMAN:
        return _lzhf_decompress_backend(payload, expected_size, "native")
    if codec_id == CODEC_WORD_LZ_HUFFMAN:
        from nce_worddict_v13 import decode
        from nce_lzhf_native_v13 import NativeLZHFCodecV13
        return decode(payload, expected_size, NativeLZHFCodecV13())
    if codec_id == CODEC_BMTF_LZ_HUFFMAN:
        from nce_bmtf_v13 import decode
        from nce_lzhf_native_v13 import NativeLZHFCodecV13
        return decode(payload, expected_size, NativeLZHFCodecV13())
    if codec_id == CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN:
        from nce_combined_v13 import decode
        from nce_lzhf_native_v13 import NativeLZHFCodecV13
        return decode(payload, expected_size, NativeLZHFCodecV13())
    raise ValueError(f"unknown baseline codec id {codec_id}")


def _run_one(name: str, raw: bytes, chunk_size: int = 1024 * 1024) -> dict:
    baseline_total = 0
    drawing_candidate_total = 0
    selected_total = 0
    eligible_chunks = 0
    winning_chunks = 0
    selected_drawing_chunks = 0
    baseline_seconds = 0.0
    drawing_encode_seconds = 0.0
    drawing_compress_seconds = 0.0
    drawing_decode_seconds = 0.0
    intermediate_total = 0
    grammar_total = 0
    atom_total = 0
    unique_atom_total = 0
    locative_total = 0
    exact = bytearray()

    chunks = [raw[i:i + chunk_size] for i in range(0, len(raw), chunk_size)] or [b""]
    for block in chunks:
        t0 = time.perf_counter()
        baseline_payload, baseline_codec, _ = _compress_chunk_worker(block, "native")
        baseline_seconds += time.perf_counter() - t0
        baseline_total += len(baseline_payload)

        t0 = time.perf_counter()
        transformed = drawing_v1.encode(block)
        drawing_encode_seconds += time.perf_counter() - t0
        if transformed is None:
            selected_total += len(baseline_payload)
            exact.extend(_decode_best(baseline_payload, baseline_codec, len(block)))
            continue

        eligible_chunks += 1
        intermediate_total += len(transformed)
        if len(block) <= 128 * 1024:
            metrics = drawing_v1.inspect(block)
            atom_total += metrics["surface_atom_count"]
            unique_atom_total += metrics["unique_surface_atoms"]
            grammar_total += len(metrics["grammar_nodes"])
            locative_total += len(metrics["locative_edges"])

        t0 = time.perf_counter()
        nested_payload, nested_codec, _ = _compress_chunk_worker(transformed, "native")
        drawing_compress_seconds += time.perf_counter() - t0
        candidate_payload = struct.pack("<I", len(transformed)) + nested_payload
        drawing_candidate_total += len(candidate_payload)

        t0 = time.perf_counter()
        unpacked_transform = _decode_best(nested_payload, nested_codec, len(transformed))
        restored = drawing_v1.decode(unpacked_transform, len(block))
        drawing_decode_seconds += time.perf_counter() - t0
        if restored != block:
            raise SystemExit(f"Drawing round-trip mismatch: {name}")
        direct_restored = _decode_best(baseline_payload, baseline_codec, len(block))
        if direct_restored != block:
            raise SystemExit(f"Baseline round-trip mismatch: {name}")

        if len(candidate_payload) < len(baseline_payload):
            winning_chunks += 1
            selected_drawing_chunks += 1
            selected_total += len(candidate_payload)
            exact.extend(restored)
        else:
            selected_total += len(baseline_payload)
            exact.extend(direct_restored)

    if bytes(exact) != raw:
        raise SystemExit(f"Selected-payload round-trip mismatch: {name}")
    delta = selected_total - baseline_total
    return {
        "corpus": name,
        "eligible": eligible_chunks > 0,
        "raw_bytes": len(raw),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "chunk_size": chunk_size,
        "chunks": len(chunks),
        "eligible_drawing_chunks": eligible_chunks,
        "drawing_winning_chunks": winning_chunks,
        "selected_drawing_chunks": selected_drawing_chunks,
        "drawing_intermediate_bytes_sum": intermediate_total,
        "baseline_payload_bytes_sum": baseline_total,
        "drawing_candidate_payload_bytes_sum": drawing_candidate_total,
        "selected_payload_bytes_sum": selected_total,
        "selected_delta_bytes_vs_baseline": delta,
        "selected_delta_percent_vs_baseline": round((delta / baseline_total) * 100, 4)
            if baseline_total else 0.0,
        "drawing_selected": selected_drawing_chunks > 0,
        "roundtrip_exact": True,
        "baseline_encode_seconds_sum": round(baseline_seconds, 6),
        "drawing_transform_seconds_sum": round(drawing_encode_seconds, 6),
        "drawing_inner_compress_seconds_sum": round(drawing_compress_seconds, 6),
        "drawing_decode_seconds_sum": round(drawing_decode_seconds, 6),
        "structure_totals": {
            "surface_atoms": atom_total,
            "unique_surface_atoms_per_chunk_sum": unique_atom_total,
            "grammar_nodes": grammar_total,
            "locative_edges": locative_total,
        },
    }


def _fixture_text() -> bytes:
    return (
        "aku suka susu di meja. Di meja diletakkan susu putih. "
        "Aku meminum susu tersebut di gelas. Di gelas ada sebuah tanda "
        "yang bergambar meja\n"
    ).encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--include-generated", action="store_true")
    parser.add_argument("--generated-only", action="store_true", help="benchmark only the generated 5 MiB corpora")
    parser.add_argument("--chunk-size", type=int, default=1024 * 1024)
    args = parser.parse_args()
    root = args.root.resolve()

    corpora: list[tuple[str, bytes]] = [] if args.generated_only else [("user_drawing_example", _fixture_text())]
    docs = (
        "README_ID.md", "README.md", "CHANGELOG.md", "VERSIONS.md",
        "docs/architecture/NCE_V13_COMPRESSION_DESIGN_ID.md",
        "docs/reports/NCE_V14_BENCHMARK_REPORT_ID.md",
    )
    if not args.generated_only:
        for rel in docs:
            path = root / rel
            if path.is_file():
                corpora.append((rel, path.read_bytes()))
    if args.include_generated or args.generated_only:
        corpus_dir = root / "corpus"
        if corpus_dir.is_dir():
            for path in sorted(corpus_dir.iterdir()):
                if path.is_file():
                    corpora.append((f"corpus/{path.name}", path.read_bytes()))

    rows = [_run_one(name, raw, args.chunk_size) for name, raw in corpora]
    report = {
        "experiment": "Drawing v1: token vocabulary + Re-Pair grammar graph",
        "version": 1,
        "algorithm": {"max_grammar_rules": drawing_v1.MAX_RULES,
                      "pair_candidates_per_round": drawing_v1.PAIR_CANDIDATES,
                      "tokenizer": "word-or-punctuation plus trailing whitespace atoms"},
        "codec_backend": "native where available",
        "selection_rule": "Drawing is only a candidate if its complete nested payload is smaller than the best direct NCE chunk payload.",
        "rows": rows,
        "summary": {
            "corpora": len(rows),
            "eligible": sum(bool(r.get("eligible")) for r in rows),
            "wins": sum(int(r.get("drawing_winning_chunks", 0)) for r in rows),
            "eligible_chunks": sum(int(r.get("eligible_drawing_chunks", 0)) for r in rows),
            "exact_roundtrips": sum(bool(r.get("roundtrip_exact")) for r in rows),
        },
    }
    report_text = json.dumps(report, ensure_ascii=False, indent=2)
    print(report_text)
    target = args.output or (root / "benchmarks" / "results" / "drawing_v1_initial.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report_text + "\n", encoding="utf-8")
    print(f"WROTE {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

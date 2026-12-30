#!/usr/bin/env python3
"""A/B test compact NHL2 Huffman tables on direct, BMTF and NCB1 payloads."""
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

CORPORA = (
    "repeated-text",
    "structured-jsonl",
    "csv",
    "python-source",
    "logs",
    "multilingual",
    "random",
)
STRATEGIES = ("direct_lzhf", "bmtf_lzhf", "ncb1")


def _peak_rss_bytes() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def _build_strategy_payloads(raw: bytes, codec) -> dict[str, dict | None]:
    from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14
    from nce.native.bmtf_native_v13 import NativeBMTFV13
    from nce.native.worddict_native_v13 import NativeWordDictV13
    import nce.core.combined_v13 as combined

    output: dict[str, dict | None] = {}

    started = time.perf_counter()
    direct = codec.compress(raw)
    direct_encode = time.perf_counter() - started
    started = time.perf_counter()
    restored = codec.decompress(direct, len(raw))
    direct_decode = time.perf_counter() - started
    if restored != raw:
        raise SystemExit("direct LZHF failed exact round-trip")
    output["direct_lzhf"] = {
        "payload": direct,
        "encode_seconds": direct_encode,
        "decode_seconds": direct_decode,
        "restored_sha256": hashlib.sha256(restored).hexdigest(),
        "inner_header": direct[:4].decode("ascii", errors="replace"),
    }

    bmtf = NativeBMTFMemoryV14()
    started = time.perf_counter()
    transformed = bmtf.transform(raw)
    if transformed is None:
        output["bmtf_lzhf"] = None
    else:
        prefix, mtf_rle = transformed
        packed = codec.compress(mtf_rle)
        bmtf_payload = prefix + len(packed).to_bytes(4, "little") + packed
        bmtf_encode = time.perf_counter() - started

        raw_size = int.from_bytes(prefix[4:8], "little")
        primary = int.from_bytes(prefix[8:12], "little")
        transformed_size = int.from_bytes(prefix[12:16], "little")
        packed_size = int.from_bytes(bmtf_payload[16:20], "little")
        if packed_size != len(bmtf_payload) - 20:
            raise SystemExit("BMTF payload packed-size mismatch")
        started = time.perf_counter()
        decoded_mtf = codec.decompress(bmtf_payload[20:], transformed_size)
        restored_bmtf = NativeBMTFV13().inverse(decoded_mtf, raw_size, primary)
        bmtf_decode = time.perf_counter() - started
        if restored_bmtf != raw:
            raise SystemExit("BMTF+LZHF failed exact round-trip")
        output["bmtf_lzhf"] = {
            "payload": bmtf_payload,
            "encode_seconds": bmtf_encode,
            "decode_seconds": bmtf_decode,
            "restored_sha256": hashlib.sha256(restored_bmtf).hexdigest(),
            "inner_header": packed[:4].decode("ascii", errors="replace"),
        }

    started = time.perf_counter()
    prepared = NativeWordDictV13().prepare(raw)
    if prepared is None:
        output["ncb1"] = None
    else:
        nwd_prefix, nwd_transformed = prepared
        intermediate = bytearray(len(nwd_prefix) + 4 + len(nwd_transformed))
        intermediate[:len(nwd_prefix)] = nwd_prefix
        intermediate[len(nwd_prefix):len(nwd_prefix) + 4] = len(nwd_transformed).to_bytes(4, "little")
        intermediate[len(nwd_prefix) + 4:] = nwd_transformed
        del prepared, nwd_prefix, nwd_transformed

        bmtf_prepared = bmtf.transform(intermediate)
        del intermediate
        if bmtf_prepared is None:
            output["ncb1"] = None
        else:
            bmtf_prefix, mtf_rle = bmtf_prepared
            packed = codec.compress(mtf_rle)
            payload = (
                b"NCB1"
                + len(raw).to_bytes(4, "little")
                + bmtf_prefix
                + len(packed).to_bytes(4, "little")
                + packed
            )
            ncb1_encode = time.perf_counter() - started

            intermediate_size = int.from_bytes(bmtf_prefix[4:8], "little")
            primary = int.from_bytes(bmtf_prefix[8:12], "little")
            mtf_size = int.from_bytes(bmtf_prefix[12:16], "little")
            packed_size = int.from_bytes(payload[24:28], "little")
            if packed_size != len(payload) - 28:
                raise SystemExit("NCB1 packed-size mismatch")
            started = time.perf_counter()
            decoded_mtf = codec.decompress(payload[28:], mtf_size)
            restored_intermediate = NativeBMTFV13().inverse(decoded_mtf, intermediate_size, primary)
            restored_ncb1 = combined._decode_nwd_intermediate(restored_intermediate, len(raw))
            ncb1_decode = time.perf_counter() - started
            if restored_ncb1 != raw:
                raise SystemExit("NCB1 failed exact round-trip")
            output["ncb1"] = {
                "payload": payload,
                "encode_seconds": ncb1_encode,
                "decode_seconds": ncb1_decode,
                "restored_sha256": hashlib.sha256(restored_ncb1).hexdigest(),
                "inner_header": packed[:4].decode("ascii", errors="replace"),
            }

    return output


def _child(corpus: str, size: int, mode: str) -> dict:
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
    from nce.native.lzhf_native_v13 import NativeLZHFCodecV13
    from nce.native.lzhf_compact_v14 import NativeLZHFCompactV14

    raw = _corpus(corpus, size)
    codec = NativeLZHFCodecV13() if mode == "baseline" else NativeLZHFCompactV14()
    built = _build_strategy_payloads(raw, codec)
    strategies = {}
    source_digest = hashlib.sha256(raw).hexdigest()
    for name, row in built.items():
        if row is None:
            strategies[name] = None
            continue
        payload = row.pop("payload")
        strategies[name] = {
            **row,
            "payload_bytes": len(payload),
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "uses_nhl2": row["inner_header"] == "NHL2",
            "legacy_reader_compatible": row["inner_header"] == "NHL1",
        }

    return {
        "corpus": corpus,
        "mode": mode,
        "target_chunk_bytes": size,
        "raw_bytes": len(raw),
        "source_sha256": source_digest,
        "strategies": strategies,
        "all_available_strategies_exact": all(
            row is None or row["restored_sha256"] == source_digest
            for row in strategies.values()
        ),
        "peak_rss_bytes": _peak_rss_bytes(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=256 * 1024)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    parser.add_argument("--child-mode", choices=("baseline", "candidate"))
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")

    if args.child_corpus:
        if args.child_mode not in ("baseline", "candidate"):
            parser.error("--child-mode is required for child execution")
        print(json.dumps(_child(args.child_corpus, args.size, args.child_mode), sort_keys=True))
        return 0

    script = str(Path(__file__).resolve())
    results = []
    for corpus in CORPORA:
        for mode in ("baseline", "candidate"):
            proc = subprocess.run(
                [sys.executable, "-B", script, "--child-corpus", corpus,
                 "--child-mode", mode, "--size", str(args.size)],
                check=True, capture_output=True, text=True,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
            results.append(json.loads(proc.stdout.strip().splitlines()[-1]))

    comparison = []
    for corpus in CORPORA:
        baseline = next(row for row in results if row["corpus"] == corpus and row["mode"] == "baseline")
        candidate = next(row for row in results if row["corpus"] == corpus and row["mode"] == "candidate")
        if baseline["source_sha256"] != candidate["source_sha256"]:
            raise SystemExit("source corpus SHA-256 mismatch between A/B processes")
        for strategy in STRATEGIES:
            base = baseline["strategies"][strategy]
            cand = candidate["strategies"][strategy]
            if base is None or cand is None:
                comparison.append({
                    "corpus": corpus,
                    "strategy": strategy,
                    "applicable": False,
                    "reason": "transform did not apply",
                })
                continue
            comparison.append({
                "corpus": corpus,
                "strategy": strategy,
                "applicable": True,
                "baseline_payload_bytes": base["payload_bytes"],
                "candidate_payload_bytes": cand["payload_bytes"],
                "saved_bytes": base["payload_bytes"] - cand["payload_bytes"],
                "saved_percent": (
                    100.0 * (base["payload_bytes"] - cand["payload_bytes"])
                    / max(1, base["payload_bytes"])
                ),
                "candidate_inner_header": cand["inner_header"],
                "candidate_uses_nhl2": cand["uses_nhl2"],
                "candidate_legacy_reader_compatible": cand["legacy_reader_compatible"],
                "baseline_encode_seconds": base["encode_seconds"],
                "candidate_encode_seconds": cand["encode_seconds"],
                "baseline_decode_seconds": base["decode_seconds"],
                "candidate_decode_seconds": cand["decode_seconds"],
                "candidate_exact": cand["restored_sha256"] == candidate["source_sha256"],
            })

    summary = {}
    for strategy in STRATEGIES:
        rows = [row for row in comparison if row["strategy"] == strategy and row["applicable"]]
        summary[strategy] = {
            "applicable_cases": len(rows),
            "candidate_nhl2_cases": sum(bool(row["candidate_uses_nhl2"]) for row in rows),
            "legacy_reader_compatible_cases": sum(bool(row["candidate_legacy_reader_compatible"]) for row in rows),
            "total_bytes_saved": sum(int(row["saved_bytes"]) for row in rows),
            "median_bytes_saved": statistics.median([int(row["saved_bytes"]) for row in rows]) if rows else None,
            "exact_candidate_cases": sum(bool(row["candidate_exact"]) for row in rows),
        }

    report = {
        "benchmark": "NCE compact LZHF NHL2 header A/B",
        "target_chunk_bytes": args.size,
        "corpora": list(CORPORA),
        "results": results,
        "comparison": comparison,
        "summary": summary,
        "interpretation": (
            "NHL2 stores a compact RLE representation of the 529 Huffman code-length "
            "bytes while retaining the NHL1 Huffman bitstream. The candidate decoder "
            "reads both NHL1 and NHL2. Legacy NHL1 decoders cannot read NHL2; this "
            "experiment is not integrated into archive codec IDs or the Stable writer."
        ),
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")

    if len(results) != len(CORPORA) * 2:
        raise SystemExit("incomplete compact LZHF benchmark result set")
    if any(not row["all_available_strategies_exact"] for row in results):
        raise SystemExit("compact LZHF failed an exact round-trip")
    if any(row["candidate_exact"] is False for row in comparison if row["applicable"]):
        raise SystemExit("compact LZHF candidate mismatch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

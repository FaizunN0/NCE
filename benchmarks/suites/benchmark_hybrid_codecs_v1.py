#!/usr/bin/env python3
"""Measure actual NCE codec choices, archive ratios, exactness and RSS by corpus."""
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
import tempfile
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


def _fit_units(units: list[bytes], size: int, *, valid_utf8: bool = False) -> bytes:
    result = bytearray()
    i = 0
    while len(result) < size:
        result.extend(units[i % len(units)])
        i += 1
    raw = bytes(result[:size])
    if valid_utf8:
        raw = raw.decode("utf-8", errors="ignore").encode("utf-8")
    return raw


def _corpus(name: str, size: int) -> bytes:
    if name == "repeated-text":
        unit = (
            "NCE Neuralese Compression Engine menyimpan teks tanpa kehilangan isi. "
            "Hybrid memilih kandidat terpadat setelah menghitung seluruh biaya header. "
            "Decoder NCE memulihkan kembali byte sumber secara persis.\n"
        ).encode("utf-8")
        return _fit_units([unit], size)

    if name == "structured-jsonl":
        units = []
        for i in range(256):
            row = {
                "timestamp": f"2026-12-28T20:{i % 60:02d}:00Z",
                "level": ("INFO", "WARN", "DEBUG")[i % 3],
                "service": "nce-compression",
                "event": "archive_chunk_processed",
                "request_id": f"req-{i:08x}",
                "profile": ("balanced", "low-memory", "maximum-ratio")[i % 3],
                "status": "complete",
                "message": "hybrid candidate measured and lossless verification passed",
                "input_bytes": 262144 + i * 17,
                "chunk_count": 1 + i % 32,
            }
            units.append((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        return _fit_units(units, size)

    if name == "csv":
        units = [
            b"record_id,department,status,region,processor,message,bytes,chunks\n"
        ]
        for i in range(256):
            line = (
                f"{i:08d},{('archive','codec','workspace','runtime')[i % 4]},"
                f"{('complete','queued','verified')[i % 3]},"
                f"{('east','west','central')[i % 3]},nce-worker,"
                f"lossless candidate selected,{100000 + i * 13},{1 + i % 16}\n"
            )
            units.append(line.encode("ascii"))
        return _fit_units(units, size)

    if name == "python-source":
        units = []
        for i in range(256):
            unit = (
                f"def encode_record_{i}(payload: bytes, chunk_size: int = 65536) -> bytes:\n"
                f"    metadata = {{'codec': 'nce-hybrid', 'record': {i}, 'verified': True}}\n"
                f"    if len(payload) > chunk_size:\n"
                f"        raise ValueError('chunk exceeds configured limit')\n"
                f"    return payload  # reversible byte-preserving transform\n\n"
            )
            units.append(unit.encode("utf-8"))
        return _fit_units(units, size)

    if name == "logs":
        units = []
        for i in range(512):
            line = (
                f"2026-12-28T20:{i % 60:02d}:{i % 60:02d}Z INFO "
                f"worker={i % 4} module=nce.core event=chunk_complete "
                f"archive_id={i:08x} result=verified codec=hybrid "
                f"message='exact byte roundtrip completed' bytes={262144 + i * 31}\n"
            )
            units.append(line.encode("ascii"))
        return _fit_units(units, size)

    if name == "multilingual":
        units = [
            "NCE menjaga seluruh byte sumber dan memverifikasi hasil pemulihan.\n",
            "Lossless compression keeps the original content exactly intact.\n",
            "圧縮データは元のバイト列と完全に一致する必要があります。\n",
            "Данные должны восстанавливаться без изменения исходного содержимого.\n",
            "Sistem memilih codec terkecil berdasarkan ukuran hasil lengkap.\n",
        ]
        return _fit_units([u.encode("utf-8") for u in units], size, valid_utf8=True)

    if name == "random":
        return random.Random(0x4E4345).randbytes(size)

    raise ValueError(f"unknown corpus: {name}")


def _peak_rss_bytes() -> int | None:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def _child(name: str, size: int) -> dict:
    import nce.core.engine_v13 as engine

    raw = _corpus(name, size)
    original_worker = engine._compress_chunk_worker
    selected = []

    def record_worker(block, codec_backend="python"):
        result = original_worker(block, codec_backend)
        code_names = {
            engine.CODEC_RAW: "RAW",
            engine.CODEC_LZSS: "LZSS",
            engine.CODEC_LZ_HUFFMAN: "LZHF",
            engine.CODEC_WORD_LZ_HUFFMAN: "NWD1+LZHF",
            engine.CODEC_BMTF_LZ_HUFFMAN: "BMTF+LZHF",
            engine.CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN: "NCB1",
        }
        selected.append({
            "codec_id": result[1],
            "codec_name": code_names.get(result[1], "UNKNOWN"),
            "payload_bytes": len(result[0]),
            "raw_fallback": bool(result[2]),
        })
        return result

    engine._compress_chunk_worker = record_worker
    before = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="nce-hybrid-corpus-") as temp_dir:
        archive = Path(temp_dir) / "corpus.nce"
        writer = engine.NCEWriter(
            archive,
            chunk_size=len(raw),
            workers=1,
            max_inflight=1,
            codec_backend="auto",
        )
        object_id = writer.add_bytes(raw, f"{name}.bin")
        writer.finalize()
        pack_seconds = time.perf_counter() - before
        archive_bytes = archive.stat().st_size

        read_start = time.perf_counter()
        with engine.NCEReader(archive, codec_backend="auto") as reader:
            restored = reader.read_object(object_id)
            verified = reader.verify()
        read_seconds = time.perf_counter() - read_start

    digest = hashlib.sha256(raw).hexdigest()
    return {
        "corpus": name,
        "raw_bytes": len(raw),
        "archive_bytes": archive_bytes,
        "archive_to_raw_ratio": archive_bytes / len(raw),
        "archive_savings_percent": (1.0 - archive_bytes / len(raw)) * 100.0,
        "selected": selected,
        "pack_seconds": round(pack_seconds, 6),
        "read_verify_seconds": round(read_seconds, 6),
        "roundtrip_exact": restored == raw,
        "verify_status": verified.get("status"),
        "source_sha256": digest,
        "restored_sha256": hashlib.sha256(restored).hexdigest(),
        "process_peak_rss_bytes": _peak_rss_bytes(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=256 * 1024)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")

    if args.child_corpus:
        print(json.dumps(_child(args.child_corpus, args.size), sort_keys=True))
        return 0

    script = str(Path(__file__).resolve())
    rows = []
    for corpus_name in CORPORA:
        proc = subprocess.run(
            [sys.executable, "-B", script, "--child-corpus", corpus_name, "--size", str(args.size)],
            check=True, capture_output=True, text=True,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        rows.append(json.loads(proc.stdout.strip().splitlines()[-1]))

    report = {
        "benchmark": "NCE hybrid codec corpus sweep v1",
        "chunk_size_target_bytes": args.size,
        "results": rows,
        "summary": {
            "case_count": len(rows),
            "exact_roundtrip_cases": sum(row["roundtrip_exact"] for row in rows),
            "verified_cases": sum(row["verify_status"] == "PASS" for row in rows),
            "selected_codec_distribution": {
                codec: sum(1 for row in rows for item in row["selected"] if item["codec_name"] == codec)
                for codec in ("RAW", "LZSS", "LZHF", "NWD1+LZHF", "BMTF+LZHF", "NCB1")
            },
        },
        "interpretation": "Generated deterministic corpora are diagnostic fixtures. Ratios are workload-specific and are not promises for arbitrary user files.",
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if report["summary"]["exact_roundtrip_cases"] != len(rows) or report["summary"]["verified_cases"] != len(rows):
        raise SystemExit("one or more corpus archives failed exact round-trip or NCE verification")
    if any(not row["selected"] or row["process_peak_rss_bytes"] is None for row in rows):
        raise SystemExit("missing worker selection or process RSS measurement")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

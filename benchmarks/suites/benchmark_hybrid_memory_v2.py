#!/usr/bin/env python3
"""Isolated peak-RSS and exactness comparison for legacy vs bounded NCE workers."""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _corpus(size: int) -> bytes:
    unit = (
        "NCE Neuralese Compression Engine menyimpan teks tanpa kehilangan isi. "
        "Hybrid memilih kandidat terpadat setelah menghitung seluruh biaya header. "
        "Decoder NCE memulihkan kembali byte sumber secara persis.\n"
    ).encode("utf-8")
    return (unit * ((size + len(unit) - 1) // len(unit)))[:size]


def _peak_rss_bytes() -> int | None:
    try:
        import resource
    except ImportError:
        return None
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def _child(worker_kind: str, size: int) -> dict:
    import nce.core.engine_v13 as engine

    if worker_kind == "legacy":
        original_worker = engine._compress_chunk_worker_legacy
    else:
        original_worker = engine._compress_chunk_worker

    selected = []

    def record_worker(block, codec_backend="python"):
        result = original_worker(block, codec_backend)
        selected.append({
            "codec_id": result[1],
            "raw_fallback": bool(result[2]),
            "payload_bytes": len(result[0]),
        })
        return result

    engine._compress_chunk_worker = record_worker
    raw = _corpus(size)
    before_gc = gc.get_stats()
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="nce-hybrid-memory-") as temp_dir:
        archive = Path(temp_dir) / "case.nce"
        writer = engine.NCEWriter(
            archive,
            chunk_size=size,
            workers=1,
            max_inflight=1,
            codec_backend="auto",
        )
        object_id = writer.add_bytes(raw, "hybrid-memory-benchmark.bin")
        writer.finalize()
        pack_seconds = time.perf_counter() - start
        archive_bytes = archive.stat().st_size

        read_start = time.perf_counter()
        with engine.NCEReader(archive, codec_backend="auto") as reader:
            restored = reader.read_object(object_id)
            verification = reader.verify()
        read_seconds = time.perf_counter() - read_start

    digest = hashlib.sha256(raw).hexdigest()
    restored_digest = hashlib.sha256(restored).hexdigest()
    return {
        "worker": worker_kind,
        "raw_bytes": len(raw),
        "archive_bytes": archive_bytes,
        "archive_to_raw_ratio": archive_bytes / len(raw),
        "savings_percent": (1.0 - archive_bytes / len(raw)) * 100.0,
        "selected_chunks": selected,
        "pack_seconds": round(pack_seconds, 6),
        "read_verify_seconds": round(read_seconds, 6),
        "roundtrip_exact": restored == raw,
        "archive_verify_status": verification.get("status"),
        "source_sha256": digest,
        "restored_sha256": restored_digest,
        "process_peak_rss_bytes": _peak_rss_bytes(),
        "gc_enabled": gc.isenabled(),
        "gc_thresholds": gc.get_threshold(),
        "gc_stats_before": before_gc,
        "gc_stats_after": gc.get_stats(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1024 * 1024)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-worker", choices=("legacy", "bounded"))
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")

    if args.child_worker:
        print(json.dumps(_child(args.child_worker, args.size), sort_keys=True))
        return 0

    rows = []
    script = str(Path(__file__).resolve())
    for worker in ("legacy", "bounded"):
        proc = subprocess.run(
            [sys.executable, "-B", script, "--child-worker", worker, "--size", str(args.size)],
            check=True, capture_output=True, text=True,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        rows.append(json.loads(proc.stdout.strip().splitlines()[-1]))

    old, new = rows
    exact = all(row["roundtrip_exact"] and row["archive_verify_status"] == "PASS" for row in rows)
    same_content = old["source_sha256"] == new["source_sha256"] == old["restored_sha256"] == new["restored_sha256"]
    same_size = old["archive_bytes"] == new["archive_bytes"]
    same_selection = old["selected_chunks"] == new["selected_chunks"]
    old_rss, new_rss = old["process_peak_rss_bytes"], new["process_peak_rss_bytes"]
    rss_delta = old_rss - new_rss if old_rss is not None and new_rss is not None else None
    report = {
        "benchmark": "NCE hybrid worker memory comparison v2",
        "size_bytes": args.size,
        "legacy": old,
        "memory_bounded": new,
        "comparison": {
            "exact_roundtrip_both": exact,
            "same_source_and_restored_sha256": same_content,
            "same_archive_bytes": same_size,
            "same_selected_chunk_codecs": same_selection,
            "peak_rss_saved_bytes": rss_delta,
            "peak_rss_saved_percent": (rss_delta / old_rss * 100.0) if rss_delta is not None and old_rss else None,
        },
        "interpretation": "Peak RSS is measured in separate fresh child processes and includes Python plus native allocations. No fixed memory saving is assumed.",
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if not exact or not same_content or not same_size or not same_selection:
        raise SystemExit("legacy and memory-bounded worker output compatibility check failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

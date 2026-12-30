#!/usr/bin/env python3
"""Full-archive A/B benchmark for BMTF v13 versus the v14 scratch-reuse encoder."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CORPORA = ("repeated-text", "structured-jsonl", "csv", "python-source", "logs", "multilingual", "random")


def peak_rss_bytes() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def child(corpus: str, size: int, mode: str) -> dict:
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
    import nce.core.engine_v13 as engine
    import nce.core.bmtf_v13 as bmtf_module
    import nce.core.combined_v13 as combined_module
    from nce.native.bmtf_native_v13 import NativeBMTFV13
    from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14

    implementation = NativeBMTFV13 if mode == "baseline" else NativeBMTFMemoryV14
    bmtf_module.NativeBMTFMemoryV14 = implementation
    combined_module.NativeBMTFMemoryV14 = implementation
    raw = _corpus(corpus, size)
    source_sha = hashlib.sha256(raw).hexdigest()
    original_worker = engine._compress_chunk_worker
    selected = []

    def recording_worker(block: bytes, codec_backend: str = "python"):
        result = original_worker(block, codec_backend)
        selected.append({
            "codec_id": result[1],
            "payload_bytes": len(result[0]),
            "payload_sha256": hashlib.sha256(result[0]).hexdigest(),
            "raw_fallback": bool(result[2]),
        })
        return result

    engine._compress_chunk_worker = recording_worker
    try:
        with tempfile.TemporaryDirectory(prefix="nce-bmtf-v14-candidate-") as temp:
            archive = Path(temp) / f"{corpus}.nce"
            started = time.perf_counter()
            writer = engine.NCEWriter(
                archive, chunk_size=len(raw), workers=1, max_inflight=1,
                codec_backend="auto",
            )
            object_id = writer.add_bytes(raw, f"{corpus}.bin")
            writer.finalize()
            pack_seconds = time.perf_counter() - started
            archive_bytes = archive.stat().st_size

            started = time.perf_counter()
            with engine.NCEReader(archive, codec_backend="auto") as reader:
                restored = reader.read_object(object_id)
                verification = reader.verify()
            verify_seconds = time.perf_counter() - started

            if restored != raw or hashlib.sha256(restored).hexdigest() != source_sha:
                raise SystemExit("archive exact round-trip failed")
            if verification.get("status") != "PASS":
                raise SystemExit("archive verify did not return PASS")
            if len(selected) != 1:
                raise SystemExit(f"expected one chunk worker call, got {len(selected)}")

            return {
                "corpus": corpus, "mode": mode, "raw_bytes": len(raw),
                "source_sha256": source_sha, "archive_bytes": archive_bytes,
                "pack_seconds": round(pack_seconds, 6),
                "verify_seconds": round(verify_seconds, 6),
                "selected": selected[0], "roundtrip_exact": True,
                "verify_status": verification.get("status"),
                "peak_rss_bytes": peak_rss_bytes(),
                "python": sys.version.split()[0], "platform": platform.platform(),
            }
    finally:
        engine._compress_chunk_worker = original_worker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1024 * 1024)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    parser.add_argument("--child-mode", choices=("baseline", "candidate"))
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")
    if args.child_corpus:
        if args.child_mode not in ("baseline", "candidate"):
            parser.error("--child-mode is required")
        print(json.dumps(child(args.child_corpus, args.size, args.child_mode), sort_keys=True))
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
        comparison.append({
            "corpus": corpus,
            "same_codec_id": baseline["selected"]["codec_id"] == candidate["selected"]["codec_id"],
            "same_payload_size": baseline["selected"]["payload_bytes"] == candidate["selected"]["payload_bytes"],
            "same_payload_sha256": baseline["selected"]["payload_sha256"] == candidate["selected"]["payload_sha256"],
            "same_archive_size": baseline["archive_bytes"] == candidate["archive_bytes"],
            "baseline_codec_id": baseline["selected"]["codec_id"],
            "candidate_codec_id": candidate["selected"]["codec_id"],
            "baseline_payload_bytes": baseline["selected"]["payload_bytes"],
            "candidate_payload_bytes": candidate["selected"]["payload_bytes"],
            "baseline_archive_bytes": baseline["archive_bytes"],
            "candidate_archive_bytes": candidate["archive_bytes"],
            "peak_rss_saved_bytes": baseline["peak_rss_bytes"] - candidate["peak_rss_bytes"],
            "candidate_roundtrip_exact": candidate["roundtrip_exact"],
            "candidate_verify_pass": candidate["verify_status"] == "PASS",
        })
    report = {
        "benchmark": "NCE BMTF v14 full archive A/B",
        "target_chunk_bytes": args.size, "corpora": list(CORPORA),
        "results": results, "comparison": comparison,
        "summary": {
            "cases": len(results), "pairs": len(comparison),
            "exact_roundtrip_cases": sum(bool(row["roundtrip_exact"]) for row in results),
            "archive_verify_pass_cases": sum(row["verify_status"] == "PASS" for row in results),
            "payload_identical_pairs": sum(bool(row["same_payload_size"] and row["same_payload_sha256"]) for row in comparison),
            "codec_identical_pairs": sum(bool(row["same_codec_id"]) for row in comparison),
            "archive_size_identical_pairs": sum(bool(row["same_archive_size"]) for row in comparison),
            "rss_reduced_pairs": sum(int(row["peak_rss_saved_bytes"]) > 0 for row in comparison),
        },
        "interpretation": (
            "Baseline and candidate run in separate processes and write, read, and verify a full NCE archive. "
            "Payload identity uses both byte length and SHA-256. Both profiles use the existing v13 decoder."
        ),
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if len(results) != 14 or len(comparison) != 7:
        raise SystemExit("incomplete full-archive BMTF A/B result set")
    if any(not row["roundtrip_exact"] or row["verify_status"] != "PASS" for row in results):
        raise SystemExit("archive round-trip or verification failed")
    if any(not row["same_codec_id"] or not row["same_payload_size"] or not row["same_payload_sha256"] or not row["same_archive_size"] for row in comparison):
        raise SystemExit("v14 changed a selected archive payload or size")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

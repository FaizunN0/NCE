#!/usr/bin/env python3
"""Compare direct NCE, grammar Drawing and Drawing Pattern Canvas profiles."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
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
PROFILES = ("fast", "balanced", "master")
LAYOUTS = ("interleaved", "columnar")
WORD_MODES = ("off", "on")
DELTA_MODES = ("off", "on")
CODE_NAMES = {
    0: "RAW", 1: "LZSS", 2: "LZHF", 3: "NWD1+LZHF",
    4: "BMTF+LZHF", 5: "NCB1",
}


def _peak_rss_bytes() -> int:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else value * 1024)


def _child(
    corpus: str, size: int, profile: str, layout: str, word_mode: str,
    delta_mode: str,
) -> dict:
    from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
    from benchmarks.suites.benchmark_drawing_v1 import _decode_best
    from nce.experiments import drawing_v1, drawing_pattern_v1
    from nce_engine_v13 import _compress_chunk_worker

    raw = _corpus(corpus, size)
    started = time.perf_counter()
    direct_payload, direct_codec, _ = _compress_chunk_worker(raw, "native")
    direct_encode_seconds = time.perf_counter() - started
    started = time.perf_counter()
    direct_restored = _decode_best(direct_payload, direct_codec, len(raw))
    direct_decode_seconds = time.perf_counter() - started
    if direct_restored != raw:
        raise SystemExit("direct NCE exact round-trip failed")

    started = time.perf_counter()
    grammar_payload, grammar_report = drawing_v1.encode_adaptive(raw)
    grammar_transform_seconds = time.perf_counter() - started
    grammar_total = None
    grammar_decode_seconds = 0.0
    if grammar_payload is not None:
        started = time.perf_counter()
        inner, codec_id, _ = _compress_chunk_worker(grammar_payload, "native")
        grammar_encode_seconds = time.perf_counter() - started
        grammar_total = 4 + len(inner)
        started = time.perf_counter()
        expanded = _decode_best(inner, codec_id, len(grammar_payload))
        grammar_restored = drawing_v1.decode(expanded, len(raw))
        grammar_decode_seconds = time.perf_counter() - started
        if grammar_restored != raw:
            raise SystemExit("grammar Drawing exact round-trip failed")
    else:
        grammar_encode_seconds = 0.0

    started = time.perf_counter()
    pattern_payload, pattern_report = drawing_pattern_v1.encode_with_report(
        raw, profile=profile, layout=layout, categorical_words=(word_mode == "on"),
        numeric_deltas=(delta_mode == "on"),
    )
    pattern_transform_seconds = time.perf_counter() - started
    pattern_total = None
    pattern_decode_seconds = 0.0
    pattern_inner_encode_seconds = 0.0
    if pattern_payload is not None:
        started = time.perf_counter()
        inner, codec_id, _ = _compress_chunk_worker(pattern_payload, "native")
        pattern_inner_encode_seconds = time.perf_counter() - started
        pattern_total = 4 + len(inner)
        started = time.perf_counter()
        expanded = _decode_best(inner, codec_id, len(pattern_payload))
        pattern_restored = drawing_pattern_v1.decode(expanded, len(raw))
        pattern_decode_seconds = time.perf_counter() - started
        if pattern_restored != raw:
            raise SystemExit("Pattern Drawing exact round-trip failed")

    candidates = [(len(direct_payload), "NCE")]
    if grammar_total is not None:
        candidates.append((grammar_total, "Grammar+NCE"))
    if pattern_total is not None:
        candidates.append((pattern_total, "Pattern+NCE"))
    selected_size, selected = min(candidates, key=lambda row: row[0])
    digest = hashlib.sha256(raw).hexdigest()
    return {
        "corpus": corpus,
        "profile": profile,
        "layout": layout,
        "categorical_words": word_mode == "on",
        "numeric_deltas": pattern_report.get("numeric_deltas_enabled", False),
        "delta_mode_requested": delta_mode == "on",
        "raw_bytes": len(raw),
        "source_sha256": digest,
        "direct_nce_bytes": len(direct_payload),
        "direct_nce_codec": CODE_NAMES.get(direct_codec, "UNKNOWN"),
        "grammar_drawing_candidate_bytes": grammar_total,
        "pattern_drawing_candidate_bytes": pattern_total,
        "pattern_saved_vs_direct_bytes": (
            len(direct_payload) - pattern_total if pattern_total is not None else 0
        ),
        "pattern_report": pattern_report,
        "selected_route": selected,
        "selected_route_bytes": selected_size,
        "selected_savings_vs_direct_bytes": len(direct_payload) - selected_size,
        "encode_seconds": {
            "direct_nce": round(direct_encode_seconds, 6),
            "grammar_transform": round(grammar_transform_seconds, 6),
            "grammar_nested_nce": round(grammar_encode_seconds, 6),
            "pattern_transform": round(pattern_transform_seconds, 6),
            "pattern_nested_nce": round(pattern_inner_encode_seconds, 6),
        },
        "decode_seconds": {
            "direct_nce": round(direct_decode_seconds, 6),
            "grammar_plus_nce": round(grammar_decode_seconds, 6),
            "pattern_plus_nce": round(pattern_decode_seconds, 6),
        },
        "roundtrip_exact": True,
        "process_peak_rss_bytes": _peak_rss_bytes(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=65536)
    parser.add_argument("--profiles", default="fast,balanced,master")
    parser.add_argument("--layouts", default="interleaved,columnar")
    parser.add_argument("--word-modes", default="off,on")
    parser.add_argument("--delta-modes", default="off,on")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child-corpus", choices=CORPORA)
    parser.add_argument("--child-profile", choices=PROFILES)
    parser.add_argument("--child-layout", choices=LAYOUTS)
    parser.add_argument("--child-word-mode", choices=WORD_MODES)
    parser.add_argument("--child-delta-mode", choices=DELTA_MODES)
    args = parser.parse_args()
    if not 4096 <= args.size <= 4 * 1024 * 1024:
        parser.error("--size must be between 4096 and 4194304 bytes")

    if args.child_corpus:
        if (
            args.child_profile not in PROFILES or args.child_layout not in LAYOUTS
            or args.child_word_mode not in WORD_MODES
            or args.child_delta_mode not in DELTA_MODES
        ):
            parser.error(
                "--child-profile, --child-layout, --child-word-mode and --child-delta-mode are required"
            )
        print(json.dumps(
            _child(
                args.child_corpus, args.size, args.child_profile,
                args.child_layout, args.child_word_mode, args.child_delta_mode,
            ),
            sort_keys=True,
        ))
        return 0

    profiles = tuple(part.strip() for part in args.profiles.split(",") if part.strip())
    layouts = tuple(part.strip() for part in args.layouts.split(",") if part.strip())
    word_modes = tuple(part.strip() for part in args.word_modes.split(",") if part.strip())
    delta_modes = tuple(part.strip() for part in args.delta_modes.split(",") if part.strip())
    if not profiles or any(profile not in PROFILES for profile in profiles):
        parser.error(f"--profiles must be a comma-separated subset of {PROFILES}")
    if not layouts or any(layout not in LAYOUTS for layout in layouts):
        parser.error(f"--layouts must be a comma-separated subset of {LAYOUTS}")
    if not word_modes or any(mode not in WORD_MODES for mode in word_modes):
        parser.error(f"--word-modes must be a comma-separated subset of {WORD_MODES}")
    if not delta_modes or any(mode not in DELTA_MODES for mode in delta_modes):
        parser.error(f"--delta-modes must be a comma-separated subset of {DELTA_MODES}")

    script = str(Path(__file__).resolve())
    rows = []
    for corpus in CORPORA:
        for profile in profiles:
            for layout in layouts:
                for word_mode in word_modes:
                    for delta_mode in delta_modes:
                        proc = subprocess.run(
                            [sys.executable, "-B", script, "--child-corpus", corpus,
                             "--child-profile", profile, "--child-layout", layout,
                             "--child-word-mode", word_mode, "--child-delta-mode", delta_mode,
                             "--size", str(args.size)],
                            check=True, capture_output=True, text=True,
                            env={**os.environ, "PYTHONHASHSEED": "0"},
                        )
                        rows.append(json.loads(proc.stdout.strip().splitlines()[-1]))

    summaries = []
    for profile in profiles:
        for layout in layouts:
            for word_mode in word_modes:
                for delta_mode in delta_modes:
                    subset = [
                        row for row in rows
                        if row["profile"] == profile and row["layout"] == layout
                        and row["categorical_words"] == (word_mode == "on")
                        and row["delta_mode_requested"] == (delta_mode == "on")
                    ]
                    if len(subset) != len(CORPORA):
                        raise SystemExit(
                            f"incomplete benchmark group: profile={profile}, layout={layout}, "
                            f"words={word_mode}, delta={delta_mode}, "
                            f"expected={len(CORPORA)}, actual={len(subset)}"
                        )
                    summaries.append({
                        "profile": profile,
                        "layout": layout,
                        "categorical_words": word_mode == "on",
                        "delta_mode_requested": delta_mode == "on",
                    "corpora": len(subset),
                    "exact_roundtrip_cases": sum(row["roundtrip_exact"] for row in subset),
                    "direct_nce_bytes": sum(row["direct_nce_bytes"] for row in subset),
                    "pattern_candidate_bytes": sum(
                        row["pattern_drawing_candidate_bytes"] or row["direct_nce_bytes"]
                        for row in subset
                    ),
                    "pattern_saved_vs_direct_bytes": sum(
                        row["pattern_saved_vs_direct_bytes"] for row in subset
                    ),
                    "selected_route_bytes": sum(
                        row["selected_route_bytes"] for row in subset
                    ),
                    "selected_savings_vs_direct_bytes": sum(
                        row["selected_savings_vs_direct_bytes"] for row in subset
                    ),
                    "pattern_winning_corpora": sum(
                        row["selected_route"] == "Pattern+NCE" for row in subset
                    ),
                    "constant_slots_literalized": sum(
                        row["pattern_report"].get("constant_slots_literalized", 0)
                        for row in subset
                    ),
                    "categorical_word_slots": sum(
                        row["pattern_report"].get("categorical_word_slots", 0)
                        for row in subset
                    ),
                    "delta_digit_columns": sum(
                        row["pattern_report"].get("delta_digit_columns", 0)
                        for row in subset
                    ),
                    "pattern_transform_seconds": round(
                        sum(row["encode_seconds"]["pattern_transform"] for row in subset), 6
                    ),
                    "peak_rss_max_bytes": max(
                        row["process_peak_rss_bytes"] for row in subset
                    ),
                })

    report = {
        "benchmark": "NCE Drawing Pattern Canvas wire v1-v6 categorical and delta A/B",
        "size": args.size,
        "corpora": list(CORPORA),
        "profiles": list(profiles),
        "layouts": list(layouts),
        "word_modes": list(word_modes),
        "delta_modes": list(delta_modes),
        "results": rows,
        "summary_by_profile": summaries,
        "warning": "Generated deterministic corpora are diagnostic fixtures; exact round-trip is required and compression gains are workload-specific.",
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if any(not row["roundtrip_exact"] for row in rows):
        raise SystemExit("one or more Drawing Pattern cases failed exact round-trip")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

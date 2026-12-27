#!/usr/bin/env python3
"""Create deterministic synthetic text fixtures for repeatable NCE tests."""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINES = (
    "NCE is a lossless chunk-indexed archive engine.\n",
    "Object identity is distinct from byte-content identity.\n",
    '{"type":"record","status":"valid","source":"synthetic"}\n',
    "# Offline-first compression research\n",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "corpus")
    parser.add_argument("--lines", type=int, default=10000)
    args = parser.parse_args()
    if args.lines < 1:
        parser.error("--lines must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output / "nce_synthetic_mixed.txt"
    with target.open("wb") as stream:
        for i in range(args.lines):
            stream.write(LINES[i % len(LINES)].encode("utf-8"))
    print(f"WROTE {target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Restore bundled tests, compatibility fixtures and benchmark sources with SHA-256 checks."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "tests" / "_bundle"
MANIFEST = BUNDLE / "manifest.json"


def _allowed_root(target_rel: PurePosixPath) -> Path:
    parts = target_rel.parts
    if parts and parts[0] == "tests":
        return (ROOT / "tests").resolve()
    if parts[:2] == ("compat", "v12") and len(parts) == 3:
        return (ROOT / "compat" / "v12").resolve()
    if parts[:2] == ("benchmarks", "results"):
        return (ROOT / "benchmarks" / "results").resolve()
    if parts[:2] == ("benchmarks", "suites"):
        return (ROOT / "benchmarks" / "suites").resolve()
    raise SystemExit(f"Target is outside allowed restore roots: {target_rel.as_posix()!r}")


def _restore_entry(entry: dict) -> None:
    target_rel = PurePosixPath(entry.get("target", ""))
    if target_rel.is_absolute() or ".." in target_rel.parts or not target_rel.parts:
        raise SystemExit(f"Unsafe target path: {entry.get('target')!r}")
    allowed_root = _allowed_root(target_rel)
    names = entry.get("bundle_files")
    if not isinstance(names, list) or not names:
        raise SystemExit(f"No bundle files for {entry.get('target')!r}")

    parts = []
    for name in names:
        if not name or PurePosixPath(name).name != name:
            raise SystemExit(f"Unsafe bundle filename: {name!r}")
        try:
            parts.append((BUNDLE / name).read_text(encoding="ascii"))
        except (OSError, UnicodeError) as exc:
            raise SystemExit(f"Cannot read bundle part {name!r}: {exc}") from exc

    try:
        payload = gzip.decompress(base64.b64decode("".join(parts), validate=True))
    except (ValueError, OSError, EOFError) as exc:
        raise SystemExit(f"Cannot decode {entry.get('target')!r}: {exc}") from exc

    if hashlib.sha256(payload).hexdigest() != entry.get("sha256"):
        raise SystemExit(f"SHA-256 mismatch for {entry.get('target')!r}")

    target = (ROOT / Path(*target_rel.parts)).resolve()
    if not target.is_relative_to(allowed_root):
        raise SystemExit(f"Target escapes allowed restore root: {entry.get('target')!r}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)


def main() -> int:
    try:
        entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read bundle manifest: {exc}") from exc
    if not isinstance(entries, list) or not entries:
        raise SystemExit("Bundle manifest is empty or invalid.")
    for entry in entries:
        _restore_entry(entry)
    print(f"Restored {len(entries)} bundled files (tests, fixtures, benchmarks); SHA-256 verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

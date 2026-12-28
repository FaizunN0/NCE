#!/usr/bin/env python3
"""Restore compressed regression sources and compatibility fixtures with SHA-256 checks."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "tests" / "_bundle"
MANIFEST = BUNDLE / "manifest.json"


def _restore_entry(entry: dict) -> None:
    target_rel = PurePosixPath(entry.get("target", ""))
    if target_rel.is_absolute() or ".." in target_rel.parts or not target_rel.parts:
        raise SystemExit(f"Unsafe target path: {entry.get('target')!r}")

    # Only the test tree and the dedicated v1.2 compatibility-fixture folder
    # can be written by this restoration helper.
    if target_rel.parts[0] == "tests":
        allowed_root = (ROOT / "tests").resolve()
    elif target_rel.parts[:2] == ("compat", "v12") and len(target_rel.parts) == 3:
        allowed_root = (ROOT / "compat" / "v12").resolve()
    else:
        raise SystemExit(f"Target is outside allowed restore roots: {entry.get('target')!r}")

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
        raise SystemExit(f"Cannot read test bundle manifest: {exc}") from exc
    if not isinstance(entries, list) or not entries:
        raise SystemExit("Test bundle manifest is empty or invalid.")

    for entry in entries:
        _restore_entry(entry)
    print(f"Restored {len(entries)} regression sources/fixtures; SHA-256 verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

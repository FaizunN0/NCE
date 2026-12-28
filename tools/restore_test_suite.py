#!/usr/bin/env python3
"""Restore the complete regression suite from individually compressed source modules."""
from __future__ import annotations
import base64, gzip, hashlib, json
from pathlib import Path, PurePosixPath
ROOT=Path(__file__).resolve().parents[1]
BUNDLE=ROOT/"tests"/"_bundle"
MANIFEST=BUNDLE/"manifest.json"

def main()->int:
    try:
        entries=json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read test bundle manifest: {exc}") from exc
    if not isinstance(entries,list) or not entries:
        raise SystemExit("Test bundle manifest is empty or invalid.")
    tests_root=(ROOT/"tests").resolve()
    restored=0
    for entry in entries:
        target_rel=PurePosixPath(entry.get("target",""))
        if target_rel.is_absolute() or ".." in target_rel.parts or not target_rel.parts or target_rel.parts[0]!="tests":
            raise SystemExit(f"Unsafe target path: {entry.get('target')!r}")
        names=entry.get("bundle_files")
        if not isinstance(names,list) or not names:
            raise SystemExit(f"No bundle files for {entry.get('target')!r}")
        parts=[]
        for name in names:
            if not name or PurePosixPath(name).name!=name:
                raise SystemExit(f"Unsafe bundle filename: {name!r}")
            try: parts.append((BUNDLE/name).read_text(encoding="ascii"))
            except (OSError,UnicodeError) as exc:
                raise SystemExit(f"Cannot read bundle part {name!r}: {exc}") from exc
        try: payload=gzip.decompress(base64.b64decode("".join(parts),validate=True))
        except (ValueError,OSError,EOFError) as exc:
            raise SystemExit(f"Cannot decode {entry.get('target')!r}: {exc}") from exc
        if hashlib.sha256(payload).hexdigest()!=entry.get("sha256"):
            raise SystemExit(f"SHA-256 mismatch for {entry.get('target')!r}")
        target=(ROOT/Path(*target_rel.parts)).resolve()
        if not target.is_relative_to(tests_root):
            raise SystemExit(f"Target escapes tests/: {entry.get('target')!r}")
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(payload);restored+=1
    print(f"Restored {restored} regression test modules; SHA-256 verified.")
    return 0
if __name__=="__main__":
    raise SystemExit(main())

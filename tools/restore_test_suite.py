#!/usr/bin/env python3
"""Restore the full NCE test suite from a compact, source-controlled ZIP."""
from __future__ import annotations

import stat
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "tests" / "full_suite.zip"
REQUIRED = {
    "tests/integration/archive/test_v13.py",
    "tests/integration/test_v14_tui.py",
    "tests/integration/test_v143_native_build_concurrency.py",
    "tests/unit/codecs/test_v14_native_lzss.py",
    "tests/unit/codecs/test_v14_native_worddict_decode.py",
    "tests/unit/test_package_reproducibility.py",
    "tests/unit/test_project_layout.py",
    "tests/unit/test_v143_editions.py",
    "tests/unit/test_v14_context_predictor.py",
}


def main() -> int:
    if not BUNDLE.is_file():
        raise SystemExit(f"Missing full test bundle: {BUNDLE}")

    try:
        archive = zipfile.ZipFile(BUNDLE, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"Invalid test bundle: {exc}") from exc

    with archive:
        infos = archive.infolist()
        names = {info.filename for info in infos}
        missing = REQUIRED - names
        if missing:
            raise SystemExit("Test bundle is incomplete: " + ", ".join(sorted(missing)))

        tests_root = (ROOT / "tests").resolve()
        for info in infos:
            member = PurePosixPath(info.filename)
            if member.is_absolute() or ".." in member.parts or not member.parts:
                raise SystemExit(f"Unsafe path in test bundle: {info.filename!r}")
            if member.parts[0] != "tests":
                raise SystemExit(f"Unexpected path outside tests/: {info.filename!r}")
            unix_mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(unix_mode):
                raise SystemExit(f"Symlink not allowed in test bundle: {info.filename!r}")
            target = (ROOT / Path(*member.parts)).resolve()
            if not target.is_relative_to(tests_root):
                raise SystemExit(f"Path escapes tests/: {info.filename!r}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                payload = archive.read(info)
            except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                raise SystemExit(f"Cannot read {info.filename!r}: {exc}") from exc
            target.write_bytes(payload)

    print(f"Restored full test suite: {len(infos)} files; {len(REQUIRED)} required modules verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

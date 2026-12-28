#!/usr/bin/env python3
"""Build deterministic NCE source and profile ZIPs with the Python stdlib."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "NCE_VERSION.txt").read_text(encoding="utf-8").strip()
EDITIONS = {
    "source": ("balanced", 1048576, 1),
    "low-memory": ("low-memory", 262144, 1),
    "balanced": ("balanced", 1048576, 1),
    "maximum-ratio": ("maximum-ratio", 4194304, 1),
    "swarm": ("swarm", 262144, 2),
}
EXCLUDED = {".git", "dist", "__pycache__", ".venv", "venv", "corpus", ".pytest_cache"}
EXCLUDED_SUFFIXES = {".pyc", ".so", ".dylib", ".dll"}


def copy_edition(destination: Path, edition: str) -> None:
    profile, chunk_size, workers = EDITIONS[edition]
    destination.mkdir(parents=True, exist_ok=True)
    for src in sorted(ROOT.rglob("*")):
        rel = src.relative_to(ROOT)
        if not src.is_file() or any(part in EXCLUDED for part in rel.parts):
            continue
        if src.suffix.lower() in EXCLUDED_SUFFIXES or ".build.txt" in src.name:
            continue
        if rel.as_posix() == "MANIFEST.sha256":
            continue
        target = destination / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
    config = {
        "display_name": f"NCE {edition.replace('-', ' ').title()} Edition",
        "default_profile": profile, "chunk_size_bytes": chunk_size,
        "workers": workers, "edition_id": edition,
        "version": VERSION,
    }
    (destination / "nce_edition.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rows = []
    for path in sorted(destination.rglob("*")):
        if path.is_file() and path.name != "MANIFEST.sha256":
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            rows.append(f"{digest}  {path.relative_to(destination).as_posix()}")
    (destination / "MANIFEST.sha256").write_text("\n".join(rows) + "\n", encoding="utf-8")


def write_zip(folder: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            info = zipfile.ZipInfo(
                (Path(folder.name) / path.relative_to(folder)).as_posix(),
                date_time=(2026, 1, 1, 0, 0, 0),
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100644 & 0xFFFF) << 16
            zf.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED,
                        compresslevel=9)


def make_zip(folder: Path, path: Path) -> None:
    """Public, deterministic ZIP writer retained for test/downstream compatibility."""
    write_zip(folder, path)


def build(output: Path) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for edition in EDITIONS:
        label = edition.replace("-", "_").title().replace("_", "-")
        folder = output / f"NCE_v{VERSION}_{label}"
        if folder.exists():
            shutil.rmtree(folder)
        copy_edition(folder, edition)
        target = output / f"NCE_v{VERSION}_{label}.zip"
        target.unlink(missing_ok=True)
        make_zip(folder, target)
        results.append(target)
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    for path in build(args.output):
        print(f"{path.name}\t{path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

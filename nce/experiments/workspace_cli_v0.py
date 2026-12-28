"""Small standard-library CLI for the experimental NCE Workspace v0 layer.

Run with: python -m nce.experiments.workspace_cli_v0
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .workspace_v0 import WorkspaceError, WorkspaceReader, pack


def _dump(value: dict) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nce-workspace",
        description="Experimental file/directory archive commands using the native NCE engine.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    pack_parser = commands.add_parser("pack", help="pack one file or directory into a native NCE archive")
    pack_parser.add_argument("source", type=Path)
    pack_parser.add_argument("-o", "--output", required=True, type=Path)
    pack_parser.add_argument("--chunk-size", type=int, default=65536)
    pack_parser.add_argument("--workers", type=int, default=1)
    pack_parser.add_argument("--codec-backend", choices=("auto", "native", "python"), default="auto")
    pack_parser.add_argument("--overwrite", action="store_true")

    list_parser = commands.add_parser("list", help="list entries without extracting file contents")
    list_parser.add_argument("archive", type=Path)
    list_parser.add_argument("--codec-backend", choices=("auto", "native", "python"), default="auto")

    verify_parser = commands.add_parser("verify", help="verify NCE structure and all Workspace file hashes")
    verify_parser.add_argument("archive", type=Path)
    verify_parser.add_argument("--codec-backend", choices=("auto", "native", "python"), default="auto")

    unpack_parser = commands.add_parser("unpack", help="restore the full file/directory tree")
    unpack_parser.add_argument("archive", type=Path)
    unpack_parser.add_argument("-o", "--output", required=True, type=Path)
    unpack_parser.add_argument("--overwrite", action="store_true")
    unpack_parser.add_argument("--codec-backend", choices=("auto", "native", "python"), default="auto")

    extract_parser = commands.add_parser("extract", help="restore one file by its path inside the Workspace")
    extract_parser.add_argument("archive", type=Path)
    extract_parser.add_argument("path", help="relative POSIX path inside the Workspace")
    extract_parser.add_argument("-o", "--output", required=True, type=Path)
    extract_parser.add_argument("--overwrite", action="store_true")
    extract_parser.add_argument("--codec-backend", choices=("auto", "native", "python"), default="auto")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            report = pack(
                args.source,
                args.output,
                chunk_size=args.chunk_size,
                workers=args.workers,
                codec_backend=args.codec_backend,
                overwrite=args.overwrite,
            )
            _dump(report)
            return 0

        with WorkspaceReader(args.archive, codec_backend=args.codec_backend) as workspace:
            if args.command == "list":
                _dump({
                    "archive": str(args.archive),
                    "root": workspace.root,
                    "entries": workspace.list_entries(),
                })
            elif args.command == "verify":
                report = workspace.verify()
                _dump(report)
                return 0 if report.get("valid") else 1
            elif args.command == "unpack":
                _dump(workspace.unpack(args.output, overwrite=args.overwrite))
            elif args.command == "extract":
                _dump(workspace.extract_file(args.path, args.output, overwrite=args.overwrite))
            else:
                parser.error("unknown command")
        return 0
    except (WorkspaceError, OSError, ValueError) as exc:
        print(f"nce-workspace: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

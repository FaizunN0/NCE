"""Experimental directory/single-file Workspace layer over the existing NCE archive.

This is a logical workspace manifest stored inside the native NCE object archive.
It does not create a second compression format and does not change the legacy
NCE archive writer/reader. Workspace-aware operations require the NCE engine.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import shutil
import tempfile
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Any

from nce import NCEReader, NCEWriter

MAGIC = "NCEW"
VERSION = 0
MANIFEST_OBJECT_ID = "4e4345574f524b53504143454d414e31"
MANIFEST_OBJECT_NAME = "NCE_WORKSPACE_MANIFEST_V0"
FILE_OBJECT_NAME_PREFIX = "NCEW_FILE_"
DEFAULT_CHUNK_SIZE = 64 * 1024
HASH_READ_SIZE = 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 1_000_000
MAX_FILE_BYTES = (1 << 63) - 1
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_OBJECT_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_WINDOWS_RESERVED_RE = re.compile(r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$", re.IGNORECASE)


class WorkspaceError(ValueError):
    """Invalid workspace input, manifest, archive, or extraction target."""


def _safe_relative_path(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise WorkspaceError("workspace path must be a non-empty string")
    value = unicodedata.normalize("NFC", value)
    if "\x00" in value or "\\" in value:
        raise WorkspaceError("workspace path contains a forbidden character")
    if value.startswith("/") or _DRIVE_RE.match(value):
        raise WorkspaceError("absolute and drive-prefixed paths are forbidden")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts:
        raise WorkspaceError("workspace path must be relative")
    if any(part in ("", ".", "..") for part in path.parts):
        raise WorkspaceError("workspace path contains an unsafe component")
    for part in path.parts:
        if part.endswith((".", " ")) or any(char in part for char in '<>:"|?*'):
            raise WorkspaceError("workspace path contains a non-portable Windows component")
        if _WINDOWS_RESERVED_RE.fullmatch(part):
            raise WorkspaceError("workspace path uses a reserved Windows device name")
    normalized = path.as_posix()
    if normalized != value:
        raise WorkspaceError("workspace path is not in canonical POSIX form")
    return normalized


def _safe_root_name(value: str) -> str:
    result = _safe_relative_path(value)
    if "/" in result:
        raise WorkspaceError("workspace root name must be one path component")
    return result


def _hash_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as stream:
        while True:
            block = stream.read(HASH_READ_SIZE)
            if not block:
                break
            total += len(block)
            if total > MAX_FILE_BYTES:
                raise WorkspaceError("file exceeds the supported 64-bit size limit")
            digest.update(block)
    return total, digest.hexdigest()


def _manifest_entry_estimate(relative: str, entry_type: str) -> int:
    encoded_path = json.dumps(relative, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if entry_type == "dir":
        return len(b'{"path":') + len(encoded_path) + len(b',"type":"dir"}') + 1
    # Reserve maximum-width uint64 decimal and full SHA-256/object-ID strings.
    return (
        len(b'{"object_id":"') + 32 + len(b'","path":') + len(encoded_path)
        + len(b',"sha256":"') + 64 + len(b'","size":')
        + 20 + len(b',"type":"file"}') + 1
    )


def _scan_source(source: Path) -> tuple[str, str, list[dict[str, Any]], list[tuple[str, Path]]]:
    try:
        source_stat = source.lstat()
    except OSError as exc:
        raise WorkspaceError(f"cannot inspect source: {exc}") from exc
    if stat.S_ISLNK(source_stat.st_mode):
        raise WorkspaceError("symbolic-link roots are not supported in Workspace v0")
    root_name = _safe_root_name(source.name)
    if stat.S_ISREG(source_stat.st_mode):
        return "file", root_name, [], [(root_name, source)]

    if not stat.S_ISDIR(source_stat.st_mode):
        raise WorkspaceError("Workspace v0 supports regular files and directories only")

    entries: list[dict[str, Any]] = []
    files: list[tuple[str, Path]] = []
    seen: set[str] = set()
    estimated_manifest_bytes = 512
    entry_count = 0
    for current, dirnames, filenames in os.walk(source, topdown=True, followlinks=False):
        current_path = Path(current)
        dirnames.sort()
        filenames.sort()
        for dirname in list(dirnames):
            item = current_path / dirname
            item_stat = item.lstat()
            if stat.S_ISLNK(item_stat.st_mode) or not stat.S_ISDIR(item_stat.st_mode):
                raise WorkspaceError(f"non-regular directory entry is not supported: {item}")
            relative = _safe_relative_path(item.relative_to(source).as_posix())
            folded = relative.casefold()
            if folded in seen:
                raise WorkspaceError("duplicate path after case-fold normalization")
            seen.add(folded)
            entry_count += 1
            estimated_manifest_bytes += _manifest_entry_estimate(relative, "dir")
            if entry_count > MAX_ENTRIES or estimated_manifest_bytes > MAX_MANIFEST_BYTES:
                raise WorkspaceError("directory tree exceeds Workspace manifest limits")
            entries.append({"type": "dir", "path": relative})
        for filename in filenames:
            item = current_path / filename
            item_stat = item.lstat()
            if stat.S_ISLNK(item_stat.st_mode) or not stat.S_ISREG(item_stat.st_mode):
                raise WorkspaceError(f"non-regular file entry is not supported: {item}")
            relative = _safe_relative_path(item.relative_to(source).as_posix())
            folded = relative.casefold()
            if folded in seen:
                raise WorkspaceError("duplicate path after case-fold normalization")
            seen.add(folded)
            entry_count += 1
            estimated_manifest_bytes += _manifest_entry_estimate(relative, "file")
            if entry_count > MAX_ENTRIES or estimated_manifest_bytes > MAX_MANIFEST_BYTES:
                raise WorkspaceError("directory tree exceeds Workspace manifest limits")
            files.append((relative, item))

    entries.sort(key=lambda row: (row["path"].encode("utf-8"), row["type"]))
    files.sort(key=lambda row: row[0].encode("utf-8"))
    if len(entries) + len(files) > MAX_ENTRIES:
        raise WorkspaceError("directory contains too many entries")
    return "directory", root_name, entries, files


def _validate_manifest(manifest: Any) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise WorkspaceError("workspace manifest must be a JSON object")
    version = manifest.get("version")
    if manifest.get("magic") != MAGIC or not isinstance(version, int) or isinstance(version, bool) or version != VERSION:
        raise WorkspaceError("unsupported Workspace magic or version")
    root = manifest.get("root")
    if not isinstance(root, dict):
        raise WorkspaceError("workspace manifest is missing its root descriptor")
    root_type = root.get("type")
    if root_type not in ("file", "directory"):
        raise WorkspaceError("unsupported workspace root type")
    root_name = _safe_root_name(root.get("name"))
    entries = manifest.get("entries")
    if not isinstance(entries, list) or len(entries) > MAX_ENTRIES:
        raise WorkspaceError("workspace entry table is invalid or too large")

    seen_paths: set[str] = set()
    object_ids: set[str] = set()
    path_types: dict[str, str] = {}
    casefold_prefixes: dict[str, str] = {}
    clean_entries: list[dict[str, Any]] = []
    for row in entries:
        if not isinstance(row, dict):
            raise WorkspaceError("workspace entry must be an object")
        entry_type = row.get("type")
        relative = _safe_relative_path(row.get("path"))
        folded = relative.casefold()
        parts = PurePosixPath(relative).parts
        for index in range(1, len(parts) + 1):
            prefix = PurePosixPath(*parts[:index]).as_posix()
            prefix_key = prefix.casefold()
            prior_prefix = casefold_prefixes.get(prefix_key)
            if prior_prefix is not None and prior_prefix != prefix:
                raise WorkspaceError("path component collides after case-fold normalization")
            casefold_prefixes[prefix_key] = prefix
        if folded in seen_paths:
            raise WorkspaceError("duplicate path in workspace manifest")
        seen_paths.add(folded)
        if entry_type == "dir":
            clean_entries.append({"type": "dir", "path": relative})
            path_types[relative] = "dir"
            continue
        if entry_type != "file":
            raise WorkspaceError("unknown workspace entry type")
        object_id = row.get("object_id")
        size = row.get("size")
        digest = row.get("sha256")
        if not isinstance(object_id, str) or not _OBJECT_ID_RE.fullmatch(object_id) or object_id == MANIFEST_OBJECT_ID:
            raise WorkspaceError("workspace file entry has an invalid 32-hex object ID")
        if object_id in object_ids:
            raise WorkspaceError("duplicate object ID in workspace manifest")
        object_ids.add(object_id)
        if not isinstance(size, int) or isinstance(size, bool) or not 0 <= size <= MAX_FILE_BYTES:
            raise WorkspaceError("workspace file entry has an invalid size")
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise WorkspaceError("workspace file entry has an invalid SHA-256")
        clean_entries.append({
            "type": "file", "path": relative, "object_id": object_id,
            "size": size, "sha256": digest,
        })
        path_types[relative] = "file"

    if root_type == "file":
        if len(clean_entries) != 1 or clean_entries[0]["type"] != "file" or clean_entries[0]["path"] != root_name:
            raise WorkspaceError("single-file workspace must contain exactly its root file")
    else:
        for relative, entry_type in path_types.items():
            parts = PurePosixPath(relative).parts
            for index in range(1, len(parts)):
                parent = PurePosixPath(*parts[:index]).as_posix()
                if path_types.get(parent) == "file":
                    raise WorkspaceError("a file entry cannot be the parent of another entry")

    clean_entries.sort(key=lambda row: (row["path"].encode("utf-8"), row["type"]))
    return {
        "magic": MAGIC,
        "version": VERSION,
        "root": {"type": root_type, "name": root_name},
        "entries": clean_entries,
    }


def _read_object_hash(reader: NCEReader, object_id: str, expected_size: int) -> str:
    digest = hashlib.sha256()
    offset = 0
    while offset < expected_size:
        take = min(HASH_READ_SIZE, expected_size - offset)
        block = reader.read_range(object_id, offset, take)
        if len(block) != take:
            raise WorkspaceError("NCE object returned a truncated range")
        digest.update(block)
        offset += take
    return digest.hexdigest()


def _commit_temp_file(temp_path: Path, destination: Path, overwrite: bool) -> None:
    if overwrite:
        os.replace(temp_path, destination)
        return
    try:
        os.link(temp_path, destination)
    except FileExistsError as exc:
        raise WorkspaceError(f"destination already exists: {destination}") from exc
    except OSError as exc:
        raise WorkspaceError(f"atomic no-overwrite placement is unavailable: {exc}") from exc
    else:
        temp_path.unlink()


def _extract_verified(reader: NCEReader, entry: dict[str, Any], destination: Path, overwrite: bool) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise WorkspaceError("refusing to replace a symbolic-link destination")
    if destination.exists() and destination.is_dir():
        raise WorkspaceError("file destination is a directory")
    if destination.exists() and not overwrite:
        raise WorkspaceError(f"destination already exists: {destination}")

    fd, temp_name = tempfile.mkstemp(prefix=f".{destination.name}.ncew-", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        reader.extract_object(entry["object_id"], temp_path)
        actual_size, actual_hash = _hash_file(temp_path)
        if actual_size != entry["size"] or actual_hash != entry["sha256"]:
            raise WorkspaceError(f"extracted file integrity mismatch: {entry['path']}")
        _commit_temp_file(temp_path, destination, overwrite)
    finally:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass


def pack(
    source: os.PathLike[str] | str,
    archive_path: os.PathLike[str] | str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    workers: int = 1,
    codec_backend: str = "auto",
    overwrite: bool = False,
) -> dict[str, Any]:
    """Pack one regular file or directory tree into a native NCE archive."""
    source_path = Path(source).absolute()
    archive = Path(archive_path).absolute()
    if not source_path.exists():
        raise WorkspaceError(f"source does not exist: {source_path}")
    if archive.exists() and not overwrite:
        raise WorkspaceError(f"archive already exists: {archive}")
    if chunk_size < 4096 or chunk_size > 4 * 1024 * 1024:
        raise WorkspaceError("chunk_size must be between 4 KiB and 4 MiB")
    if workers < 1 or workers > 32:
        raise WorkspaceError("workers must be between 1 and 32")

    root_type, root_name, directory_entries, source_files = _scan_source(source_path)
    resolved_source = source_path.resolve()
    resolved_archive = archive.resolve()
    if root_type == "file" and resolved_archive == resolved_source:
        raise WorkspaceError("archive output cannot overwrite the source file")
    if root_type == "directory" and resolved_archive.is_relative_to(resolved_source):
        raise WorkspaceError("archive output cannot be placed inside the source directory")

    archive.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{archive.name}.ncew-", suffix=".tmp", dir=archive.parent)
    os.close(fd)
    temp_archive = Path(temp_name)
    try:
        temp_archive.unlink()
        writer = NCEWriter(
            temp_archive, chunk_size=chunk_size, workers=workers,
            codec_backend=codec_backend,
        )
        entries = list(directory_entries)
        total_raw = 0
        for index, (relative, file_path) in enumerate(source_files, start=1):
            size, digest = _hash_file(file_path)
            object_name = f"{FILE_OBJECT_NAME_PREFIX}{index:08d}"
            object_id = writer.add_file(
                file_path,
                name=object_name,
                metadata={"nce_workspace_version": VERSION, "relative_path": relative},
            )
            entries.append({
                "type": "file",
                "path": relative,
                "object_id": object_id,
                "size": size,
                "sha256": digest,
            })
            total_raw += size
            if total_raw > MAX_FILE_BYTES:
                raise WorkspaceError("total workspace file bytes exceed the supported limit")

        manifest = _validate_manifest({
            "magic": MAGIC,
            "version": VERSION,
            "root": {"type": root_type, "name": root_name},
            "entries": entries,
        })
        manifest_bytes = json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        if len(manifest_bytes) > MAX_MANIFEST_BYTES:
            raise WorkspaceError("workspace manifest exceeds its configured size limit")
        writer.add_bytes(
            manifest_bytes,
            name=MANIFEST_OBJECT_NAME,
            object_id=MANIFEST_OBJECT_ID,
            metadata={"nce_workspace_version": VERSION, "role": "manifest"},
        )
        finalize_report = writer.finalize()

        check = WorkspaceReader(temp_archive)
        try:
            verification = check.verify()
        finally:
            check.close()
        if not verification["valid"]:
            raise WorkspaceError("temporary archive failed Workspace verification")

        if overwrite:
            os.replace(temp_archive, archive)
        else:
            _commit_temp_file(temp_archive, archive, overwrite=False)
        return {
            "archive_path": str(archive),
            "root_type": root_type,
            "root_name": root_name,
            "file_count": len(source_files),
            "directory_count": len(directory_entries) + (1 if root_type == "directory" else 0),
            "raw_file_bytes": total_raw,
            "manifest_bytes": len(manifest_bytes),
            "verification": verification,
            "engine_finalize": finalize_report,
        }
    finally:
        try:
            temp_archive.unlink()
        except FileNotFoundError:
            pass


class WorkspaceReader:
    """Read/list/verify/extract a Workspace through the existing NCE engine."""

    def __init__(self, archive_path: os.PathLike[str] | str, *, codec_backend: str = "auto"):
        self.archive_path = Path(archive_path)
        self._reader = NCEReader(self.archive_path, codec_backend=codec_backend)
        self._closed = False
        try:
            object_rows = self._reader.list_objects()
            if not isinstance(object_rows, list):
                raise WorkspaceError("NCE object index is malformed")
            manifest_rows = [
                row for row in object_rows
                if isinstance(row, dict) and row.get("object_id") == MANIFEST_OBJECT_ID
            ]
            if len(manifest_rows) != 1:
                raise WorkspaceError("archive does not contain exactly one Workspace manifest object")
            manifest_size = manifest_rows[0].get("size")
            if not isinstance(manifest_size, int) or isinstance(manifest_size, bool) or not 0 <= manifest_size <= MAX_MANIFEST_BYTES:
                raise WorkspaceError("workspace manifest size is invalid or exceeds its configured limit")
            raw_manifest = self._reader.read_object(MANIFEST_OBJECT_ID)
            if len(raw_manifest) != manifest_size:
                raise WorkspaceError("workspace manifest size disagrees with the NCE object index")
            try:
                parsed = json.loads(raw_manifest.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise WorkspaceError("workspace manifest is not valid UTF-8 JSON") from exc
            self._manifest = _validate_manifest(parsed)
            self._file_entries = {
                row["path"]: row for row in self._manifest["entries"] if row["type"] == "file"
            }
        except Exception as exc:
            self.close()
            if isinstance(exc, WorkspaceError):
                raise
            raise WorkspaceError("archive does not contain a readable NCE Workspace manifest") from exc

    def close(self) -> None:
        """Close the underlying NCEReader and release its archive file handle."""
        if not getattr(self, "_closed", False):
            self._reader.close()
            self._closed = True

    def __enter__(self) -> "WorkspaceReader":
        if getattr(self, "_closed", False):
            raise WorkspaceError("WorkspaceReader is already closed")
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def _ensure_open(self) -> None:
        if self._closed:
            raise WorkspaceError("WorkspaceReader is closed")

    @property
    def root(self) -> dict[str, str]:
        self._ensure_open()
        return dict(self._manifest["root"])

    def list_entries(self) -> list[dict[str, Any]]:
        self._ensure_open()
        return [dict(row) for row in self._manifest["entries"]]

    def verify(self) -> dict[str, Any]:
        self._ensure_open()
        engine_report = self._reader.verify()
        checked = 0
        total_bytes = 0
        for entry in self._file_entries.values():
            actual_hash = _read_object_hash(
                self._reader, entry["object_id"], entry["size"]
            )
            if actual_hash != entry["sha256"]:
                raise WorkspaceError(f"workspace file hash mismatch: {entry['path']}")
            checked += 1
            total_bytes += entry["size"]
        return {
            "valid": True,
            "files_checked": checked,
            "file_bytes_checked": total_bytes,
            "engine_report": engine_report,
        }

    def extract_file(
        self,
        relative_path: str,
        destination: os.PathLike[str] | str,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        self._ensure_open()
        safe_path = _safe_relative_path(relative_path)
        entry = self._file_entries.get(safe_path)
        if entry is None:
            raise WorkspaceError(f"file entry not found: {safe_path}")
        target = Path(destination).absolute()
        _extract_verified(self._reader, entry, target, overwrite)
        return {"path": str(target), "size": entry["size"], "sha256": entry["sha256"]}

    def unpack(
        self,
        destination: os.PathLike[str] | str,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        self._ensure_open()
        target_root = Path(destination).absolute()
        if target_root.exists() and target_root.is_symlink():
            raise WorkspaceError("destination root cannot be a symbolic link")
        target_root.mkdir(parents=True, exist_ok=True)
        if not target_root.is_dir():
            raise WorkspaceError("destination root must be a directory")

        root_info = self._manifest["root"]
        output_root = target_root / root_info["name"]
        if root_info["type"] == "file":
            self.extract_file(root_info["name"], output_root, overwrite=overwrite)
            return {"output_root": str(output_root), "files_extracted": 1, "directories_created": 0}

        if output_root.exists() and output_root.is_symlink():
            raise WorkspaceError("workspace output root cannot be a symbolic link")
        if output_root.exists() and not output_root.is_dir():
            raise WorkspaceError("workspace output root exists and is not a directory")
        merge_existing = output_root.exists() and overwrite
        if output_root.exists() and not overwrite:
            raise WorkspaceError(f"workspace output root already exists: {output_root}")

        staging_root: Path | None = None
        if merge_existing:
            working_root = output_root
        else:
            staging_root = Path(tempfile.mkdtemp(
                prefix=f".{root_info['name']}.ncew-",
                suffix=".tmp",
                dir=target_root,
            ))
            working_root = staging_root

        try:
            directories = [row for row in self._manifest["entries"] if row["type"] == "dir"]
            directories.sort(key=lambda row: (len(PurePosixPath(row["path"]).parts), row["path"]))
            for entry in directories:
                relative = _safe_relative_path(entry["path"])
                current = working_root
                for part in PurePosixPath(relative).parts:
                    current = current / part
                    if current.is_symlink():
                        raise WorkspaceError("refusing to traverse a symbolic link during unpack")
                    current.mkdir(exist_ok=True)

            file_count = 0
            for entry in self._file_entries.values():
                relative = _safe_relative_path(entry["path"])
                current = working_root
                parts = PurePosixPath(relative).parts
                for part in parts[:-1]:
                    current = current / part
                    if current.is_symlink():
                        raise WorkspaceError("refusing to traverse a symbolic link during unpack")
                    current.mkdir(exist_ok=True)
                    if not current.is_dir():
                        raise WorkspaceError("a parent path is not a directory")
                target = current / parts[-1]
                if target.is_symlink():
                    raise WorkspaceError("refusing to replace a symbolic link during unpack")
                _extract_verified(self._reader, entry, target, overwrite)
                file_count += 1

            if staging_root is not None:
                # Reserve the final name only after every file has been verified.
                try:
                    output_root.mkdir()
                except FileExistsError as exc:
                    raise WorkspaceError(f"workspace output root appeared during unpack: {output_root}") from exc
                try:
                    os.replace(staging_root, output_root)
                    staging_root = None
                except Exception:
                    try:
                        output_root.rmdir()
                    except OSError:
                        pass
                    raise

            return {
                "output_root": str(output_root),
                "files_extracted": file_count,
                "directories_created": len(directories) + 1,
            }
        finally:
            if staging_root is not None:
                shutil.rmtree(staging_root, ignore_errors=True)



__all__ = [
    "MAGIC", "VERSION", "DEFAULT_CHUNK_SIZE", "WorkspaceError",
    "pack", "WorkspaceReader",
]

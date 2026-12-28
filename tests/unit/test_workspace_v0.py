from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from nce.experiments.workspace_cli_v0 import main as workspace_cli_main
from nce.experiments.workspace_v0 import (
    WorkspaceError,
    WorkspaceReader,
    _safe_relative_path,
    _validate_manifest,
    MAGIC,
    VERSION,
    MAX_MANIFEST_BYTES,
    MANIFEST_OBJECT_ID,
    pack,
)


class WorkspaceV0Tests(unittest.TestCase):
    def test_directory_pack_verify_unpack_roundtrip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "project-data"
            (source / "docs" / "nested").mkdir(parents=True)
            (source / "empty-folder").mkdir()
            (source / "README.md").write_text(
                "Arsip NCE harus dapat mengembalikan byte dan struktur folder.\n" * 120,
                encoding="utf-8",
            )
            (source / "docs" / "nested" / "unicode.txt").write_text(
                "Pacitan — 日本語 — café — ꦧꦱꦗꦮ\n" * 40,
                encoding="utf-8",
            )
            (source / "docs" / "nested" / "empty.bin").write_bytes(b"")
            binary = bytes((index * 73 + 19) & 0xFF for index in range(12000))
            (source / "raw.dat").write_bytes(binary)

            archive = root / "archive.nce"
            report = pack(source, archive, chunk_size=4096, workers=1, codec_backend="auto")
            self.assertTrue(archive.is_file())
            self.assertEqual(report["root_type"], "directory")
            self.assertEqual(report["file_count"], 4)
            self.assertEqual(report["directory_count"], 4)
            self.assertGreater(report["manifest_bytes"], 0)

            with WorkspaceReader(archive) as reader:
                entries = reader.list_entries()
                self.assertEqual(sum(row["type"] == "file" for row in entries), 4)
                self.assertIn({"type": "dir", "path": "empty-folder"}, entries)
                verification = reader.verify()
                self.assertTrue(verification["valid"])
                self.assertEqual(verification["files_checked"], 4)

                destination = root / "unpacked"
                unpack_report = reader.unpack(destination)
            restored_root = destination / "project-data"
            self.assertEqual(unpack_report["files_extracted"], 4)
            self.assertEqual(
                (restored_root / "README.md").read_bytes(),
                (source / "README.md").read_bytes(),
            )
            self.assertEqual(
                (restored_root / "docs" / "nested" / "unicode.txt").read_bytes(),
                (source / "docs" / "nested" / "unicode.txt").read_bytes(),
            )
            self.assertEqual(
                (restored_root / "docs" / "nested" / "empty.bin").read_bytes(),
                b"",
            )
            self.assertEqual((restored_root / "raw.dat").read_bytes(), binary)
            self.assertTrue((restored_root / "empty-folder").is_dir())

    def test_single_file_pack_and_extract_roundtrip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "catatan.txt"
            raw = ("Teks tunggal untuk uji Workspace NCE.\n" * 200).encode("utf-8")
            source.write_bytes(raw)
            archive = root / "single.nce"
            pack(source, archive, chunk_size=4096, workers=1)

            with WorkspaceReader(archive) as reader:
                self.assertEqual(reader.root, {"type": "file", "name": "catatan.txt"})
                self.assertEqual(reader.list_entries()[0]["path"], "catatan.txt")
                verification = reader.verify()
                self.assertEqual(verification["file_bytes_checked"], len(raw))

                output = root / "extracted"
                result = reader.unpack(output)
            self.assertEqual((output / "catatan.txt").read_bytes(), raw)
            self.assertEqual(result["files_extracted"], 1)

    def test_archive_and_unpack_do_not_overwrite_silently(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.txt"
            source.write_text("isi", encoding="utf-8")
            archive = root / "archive.nce"
            pack(source, archive, chunk_size=4096)
            with self.assertRaises(WorkspaceError):
                pack(source, archive, chunk_size=4096)

            with WorkspaceReader(archive) as reader:
                destination = root / "out"
                reader.unpack(destination)
                with self.assertRaises(WorkspaceError):
                    reader.unpack(destination)

    def test_empty_directory_workspace_roundtrip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "empty-project"
            source.mkdir()
            archive = root / "empty-project.nce"
            report = pack(source, archive, chunk_size=4096)
            self.assertEqual(report["file_count"], 0)
            self.assertEqual(report["directory_count"], 1)
            with WorkspaceReader(archive) as reader:
                self.assertEqual(reader.list_entries(), [])
                self.assertTrue(reader.verify()["valid"])
                output = root / "restore"
                result = reader.unpack(output)
            self.assertEqual(result["files_extracted"], 0)
            self.assertTrue((output / "empty-project").is_dir())

    def test_rejects_unsafe_paths(self):
        for path in ("", "../outside.txt", "/absolute.txt", "C:/outside.txt", "a/../b", "a\\b"):
            with self.subTest(path=path):
                with self.assertRaises(WorkspaceError):
                    _safe_relative_path(path)

    def test_manifest_rejects_unsupported_version_and_path_collisions(self):
        base = {
            "magic": MAGIC,
            "version": VERSION,
            "root": {"type": "directory", "name": "root"},
            "entries": [],
        }
        wrong_version = dict(base, version=True)
        with self.assertRaises(WorkspaceError):
            _validate_manifest(wrong_version)

        case_collision = dict(base, entries=[
            {"type": "dir", "path": "Docs"},
            {"type": "file", "path": "docs/a.txt", "object_id": "1" * 32,
             "size": 0, "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
        ])
        with self.assertRaises(WorkspaceError):
            _validate_manifest(case_collision)

        file_parent = dict(base, entries=[
            {"type": "file", "path": "a", "object_id": "2" * 32,
             "size": 0, "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
            {"type": "file", "path": "a/b", "object_id": "3" * 32,
             "size": 0, "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
        ])
        with self.assertRaises(WorkspaceError):
            _validate_manifest(file_parent)

    def test_unpack_refuses_existing_symlink_directory(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks are not available")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "project"
            (source / "nested").mkdir(parents=True)
            (source / "nested" / "file.txt").write_text("archive content", encoding="utf-8")
            archive = root / "project.nce"
            pack(source, archive, chunk_size=4096)

            destination = root / "restore"
            output_root = destination / "project"
            output_root.mkdir(parents=True)
            outside = root / "outside"
            outside.mkdir()
            try:
                (output_root / "nested").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is not permitted")

            with WorkspaceReader(archive) as reader:
                with self.assertRaises(WorkspaceError):
                    reader.unpack(destination, overwrite=True)
            self.assertFalse((outside / "file.txt").exists())

    def test_unpack_failure_does_not_publish_partial_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "project"
            source.mkdir()
            (source / "a.txt").write_text("first file", encoding="utf-8")
            (source / "z.txt").write_text("second file", encoding="utf-8")
            archive = root / "project.nce"
            pack(source, archive, chunk_size=4096)

            destination = root / "restore"
            with WorkspaceReader(archive) as reader:
                reader._file_entries["z.txt"]["sha256"] = "0" * 64
                with self.assertRaises(WorkspaceError):
                    reader.unpack(destination)

            self.assertFalse((destination / "project").exists())
            if destination.exists():
                self.assertEqual(list(destination.glob(".project.ncew-*.tmp")), [])

    def test_rejects_nonportable_windows_path_components(self):
        for path in ("folder/CON.txt", "folder/aux", "trailing-dot.", "trailing-space ", "bad:name.txt"):
            with self.subTest(path=path):
                with self.assertRaises(WorkspaceError):
                    _safe_relative_path(path)

    def test_manifest_size_is_rejected_before_object_payload_read(self):
        fake_reader = Mock()
        fake_reader.list_objects.return_value = [{
            "object_id": MANIFEST_OBJECT_ID,
            "name": "NCE_WORKSPACE_MANIFEST_V0",
            "size": MAX_MANIFEST_BYTES + 1,
            "chunks": 1,
            "sha256": "0" * 64,
            "metadata": {},
        }]
        with patch("nce.experiments.workspace_v0.NCEReader", return_value=fake_reader):
            with self.assertRaises(WorkspaceError):
                WorkspaceReader("does-not-need-to-exist.nce")
        fake_reader.read_object.assert_not_called()
        fake_reader.close.assert_called_once()

    def test_reader_close_is_idempotent_and_blocks_further_reads(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "file.txt"
            source.write_bytes(b"reader close contract")
            archive = root / "archive.nce"
            pack(source, archive, chunk_size=4096)
            reader = WorkspaceReader(archive)
            reader.close()
            reader.close()
            with self.assertRaises(WorkspaceError):
                reader.list_entries()
            with self.assertRaises(WorkspaceError):
                reader.verify()
            with self.assertRaises(WorkspaceError):
                reader.unpack(root / "out")

    def test_workspace_cli_pack_list_verify_unpack(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "tiny-folder"
            source.mkdir()
            (source / "hello.txt").write_text("hello nce workspace\n", encoding="utf-8")
            archive = root / "tiny.nce"

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(
                    workspace_cli_main(["pack", str(source), "-o", str(archive), "--chunk-size", "4096"]),
                    0,
                )
            self.assertTrue(json.loads(stdout.getvalue())["verification"]["valid"])

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(workspace_cli_main(["list", str(archive)]), 0)
            listed = json.loads(stdout.getvalue())
            self.assertEqual(listed["root"], {"type": "directory", "name": "tiny-folder"})
            self.assertEqual(listed["entries"][0]["path"], "hello.txt")

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(workspace_cli_main(["verify", str(archive)]), 0)
            self.assertTrue(json.loads(stdout.getvalue())["valid"])

            output = root / "restore"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(workspace_cli_main(["unpack", str(archive), "-o", str(output)]), 0)
            self.assertEqual(
                (output / "tiny-folder" / "hello.txt").read_text(encoding="utf-8"),
                "hello nce workspace\n",
            )

            extracted = root / "single-extract.txt"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(
                    workspace_cli_main([
                        "extract", str(archive), "hello.txt", "-o", str(extracted)
                    ]),
                    0,
                )
            self.assertEqual(extracted.read_text(encoding="utf-8"), "hello nce workspace\n")

    def test_rejects_output_inside_source_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "folder"
            source.mkdir()
            (source / "a.txt").write_text("data", encoding="utf-8")
            with self.assertRaises(WorkspaceError):
                pack(source, source / "archive.nce", chunk_size=4096)

    def test_rejects_symbolic_link_entries(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks are not available")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "folder"
            source.mkdir()
            outside = root / "outside.txt"
            outside.write_text("outside", encoding="utf-8")
            link = source / "linked.txt"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is not permitted")
            with self.assertRaises(WorkspaceError):
                pack(source, root / "archive.nce", chunk_size=4096)


if __name__ == "__main__":
    unittest.main()

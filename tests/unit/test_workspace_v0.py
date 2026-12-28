from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

from nce.experiments.workspace_v0 import (
    WorkspaceError,
    WorkspaceReader,
    _safe_relative_path,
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

    def test_rejects_unsafe_paths(self):
        for path in ("", "../outside.txt", "/absolute.txt", "C:/outside.txt", "a/../b", "a\\b"):
            with self.subTest(path=path):
                with self.assertRaises(WorkspaceError):
                    _safe_relative_path(path)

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

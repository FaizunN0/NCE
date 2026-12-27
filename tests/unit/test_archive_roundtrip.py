from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from nce import NCEReader, NCEWriter, NCEError


class ArchiveRoundTripTests(unittest.TestCase):
    def test_python_backend_roundtrip_and_integrity(self):
        source = (b"NCE lossless test data\x00\xff\n" * 700)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "smoke.nce"
            writer = NCEWriter(archive, chunk_size=4096, workers=1,
                               codec_backend="python")
            object_id = writer.add_bytes(
                source, "binary-fixture.dat",
                metadata={"test": True, "kind": "binary"},
            )
            result = writer.finalize()
            self.assertTrue(archive.is_file())
            self.assertGreater(result["archive_bytes"], 0)

            with NCEReader(archive, codec_backend="python") as reader:
                self.assertEqual(reader.verify()["status"], "PASS")
                self.assertEqual(reader.read_object(object_id), source)
                objects = reader.list_objects()
                self.assertEqual(len(objects), 1)
                self.assertEqual(objects[0]["object_id"], object_id)

    def test_corrupt_magic_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "bad.nce"
            archive.write_bytes(b"NOT_AN_NCE_ARCHIVE")
            with self.assertRaises(NCEError):
                NCEReader(archive)


if __name__ == "__main__":
    unittest.main()

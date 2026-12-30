from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
import nce.core.engine_v13 as engine


class BMTFMemoryV14ArchiveIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = os.environ.get("CC", "gcc")
        if sys.platform != "linux" or shutil.which(compiler) is None:
            raise unittest.SkipTest("native BMTF archive integration requires Linux and a C compiler")

    def _roundtrip_with_expected_codec(self, corpus_name: str, expected_codec: int) -> None:
        raw = _corpus(corpus_name, 256 * 1024)
        with tempfile.TemporaryDirectory(prefix="nce-bmtf-v14-archive-") as temporary:
            archive = Path(temporary) / f"{corpus_name}.nce"
            original_worker = engine._compress_chunk_worker
            selected: list[int] = []

            def recording_worker(block: bytes, codec_backend: str = "python"):
                result = original_worker(block, codec_backend)
                selected.append(result[1])
                return result

            engine._compress_chunk_worker = recording_worker
            try:
                writer = engine.NCEWriter(
                    archive,
                    chunk_size=len(raw),
                    workers=1,
                    max_inflight=1,
                    codec_backend="auto",
                )
                object_id = writer.add_bytes(raw, f"{corpus_name}.bin")
                writer.finalize()
            finally:
                engine._compress_chunk_worker = original_worker

            self.assertEqual(selected, [expected_codec])
            with engine.NCEReader(archive, codec_backend="auto") as reader:
                restored = reader.read_object(object_id)
                verification = reader.verify()

            self.assertEqual(restored, raw)
            self.assertEqual(hashlib.sha256(restored).digest(), hashlib.sha256(raw).digest())
            self.assertEqual(verification.get("status"), "PASS")

    def test_bmtf_lzhf_archive_roundtrip_uses_memory_v14_encoder(self):
        self._roundtrip_with_expected_codec(
            "structured-jsonl", engine.CODEC_BMTF_LZ_HUFFMAN
        )

    def test_ncb1_archive_roundtrip_uses_memory_v14_encoder(self):
        self._roundtrip_with_expected_codec(
            "repeated-text", engine.CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN
        )


if __name__ == "__main__":
    unittest.main()

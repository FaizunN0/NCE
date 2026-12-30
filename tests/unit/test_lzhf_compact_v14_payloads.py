from __future__ import annotations

import random
import unittest

from benchmarks.suites.benchmark_hybrid_codecs_v1 import _corpus
from nce.native.lzhf_compact_v14 import NativeLZHFCompactV14
from nce.native.lzhf_native_v13 import NativeLZHFCodecV13


class NativeLZHFCompactV14PayloadTests(unittest.TestCase):
    def test_transformed_and_dictionary_style_payloads_roundtrip(self):
        compact = NativeLZHFCompactV14(NativeLZHFCodecV13())
        for corpus in ("repeated-text", "structured-jsonl", "csv", "python-source", "logs", "multilingual", "random"):
            raw = _corpus(corpus, 32768)
            with self.subTest(corpus=corpus):
                encoded = compact.compress(raw)
                restored = compact.decompress(encoded, len(raw))
                self.assertEqual(restored, raw)


if __name__ == "__main__":
    unittest.main()

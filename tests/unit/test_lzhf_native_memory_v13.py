from __future__ import annotations

import random
import unittest

from nce.native.lzhf_native_v13 import NativeLZHFCodecV13


class NativeLZHFMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codec = NativeLZHFCodecV13()

    def assert_roundtrip(self, raw: bytes) -> bytes:
        encoded = self.codec.compress(raw)
        self.assertTrue(encoded.startswith(b"NHL1"))
        restored = self.codec.decompress(encoded, len(raw))
        self.assertEqual(restored, raw)
        return encoded

    def test_empty_short_and_small_alphabet_inputs(self):
        cases = (
            b"",
            b"\x00",
            b"ab",
            b"abc",
            bytes(range(256)),
            bytes(range(256)) * 8,
        )
        for raw in cases:
            with self.subTest(size=len(raw)):
                self.assert_roundtrip(raw)

    def test_repeated_text_with_small_chunk_hash_table(self):
        raw = (b"NCE hybrid compression and lossless decode. " * 2048)[:65536]
        encoded = self.assert_roundtrip(raw)
        self.assertLess(len(encoded), len(raw))

    def test_deterministic_high_entropy_medium_chunk(self):
        rng = random.Random(0x4E4345)
        raw = bytes(rng.getrandbits(8) for _ in range(262144))
        self.assert_roundtrip(raw)

    def test_match_distance_boundary_remains_exact(self):
        rng = random.Random(0xB17F)
        prefix = bytes(rng.getrandbits(8) for _ in range(65535))
        raw = prefix + prefix[:1024]
        self.assert_roundtrip(raw)


if __name__ == "__main__":
    unittest.main()

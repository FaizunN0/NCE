from __future__ import annotations

import unittest

from nce.native.lzhf_search_v14 import (
    DEPTHS,
    NativeLZHFSearchCodecV14,
    build_lzhf_search_v14,
)


class NativeLZHFSearchV14Tests(unittest.TestCase):
    def test_profile_roundtrip_and_cross_depth_compatibility(self):
        raw = (
            b"nce hybrid encoder search depth improves match exploration. "
            b"dictionary bmtf huffman lossless data. " * 250
        )
        codecs = [NativeLZHFSearchCodecV14(depth) for depth in (64, 128, 256)]
        payloads = [codec.compress(raw) for codec in codecs]
        for codec, payload in zip(codecs, payloads):
            self.assertEqual(codec.decompress(payload, len(raw)), raw)
        self.assertEqual(codecs[1].decompress(payloads[0], len(raw)), raw)
        self.assertEqual(codecs[1].decompress(payloads[2], len(raw)), raw)

    def test_each_profile_has_its_own_build_target(self):
        paths = [build_lzhf_search_v14(depth) for depth in (64, 128, 256)]
        self.assertEqual(len(set(paths)), 3)
        self.assertTrue(all(path.is_file() for path in paths))

    def test_search_depth_is_restricted_to_tested_profiles(self):
        for invalid in (0, 1, 127, 129, 2048):
            with self.subTest(depth=invalid):
                with self.assertRaises(ValueError):
                    NativeLZHFSearchCodecV14(invalid)
        self.assertEqual(DEPTHS, (64, 128, 256, 512, 1024))


if __name__ == "__main__":
    unittest.main()

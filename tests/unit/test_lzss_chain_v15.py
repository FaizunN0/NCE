from __future__ import annotations

import unittest

from nce.native.lzss_chain_v15 import (
    DEPTHS,
    NativeLZSSChainV15,
    build_native_lzss_chain_v15,
)
from nce.native.lzss_native_v14 import NativeLZSSCodecV14


class NativeLZSSChainV15Tests(unittest.TestCase):
    @staticmethod
    def _corpus() -> bytes:
        rows = []
        for index in range(1800):
            rows.append(
                f"event=chunk status={('ok', 'warn', 'done')[index % 3]} "
                f"worker={index % 11} offset={index * 37:08d} "
                f"payload=ABRACADABRA-{index % 17:02d}\n"
            )
        rows.extend([
            "window-test:" + ("abcXYZ" * 900) + "\n",
            "window-test:" + ("abc123" * 900) + "\n",
        ])
        return "".join(rows).encode("ascii")

    def test_depth_one_is_v14_encoder_compatible(self):
        raw = self._corpus()
        baseline = NativeLZSSCodecV14()
        depth_one = NativeLZSSChainV15(1)
        self.assertEqual(depth_one.compress(raw), baseline.compress(raw))
        self.assertEqual(depth_one.decompress(baseline.compress(raw), len(raw)), raw)
        self.assertEqual(baseline.decompress(depth_one.compress(raw), len(raw)), raw)

    def test_profiles_roundtrip_and_cross_depth_compatibility(self):
        raw = self._corpus()
        depths = (1, 4, 16, 64)
        codecs = [NativeLZSSChainV15(depth) for depth in depths]
        payloads = [codec.compress(raw) for codec in codecs]
        for codec, payload in zip(codecs, payloads):
            self.assertEqual(codec.decompress(payload, len(raw)), raw)
        for decoder in codecs:
            for payload in payloads:
                self.assertEqual(decoder.decompress(payload, len(raw)), raw)
        NativeLZSSCodecV14().decompress(payloads[-1], len(raw))

    def test_depth_profiles_use_distinct_build_targets(self):
        paths = [build_native_lzss_chain_v15(depth) for depth in (1, 4, 16, 64)]
        self.assertEqual(len(set(paths)), 4)
        self.assertTrue(all(path.is_file() for path in paths))

    def test_depth_is_restricted_to_tested_profiles(self):
        for invalid in (0, 3, 128, 2048):
            with self.subTest(depth=invalid):
                with self.assertRaises(ValueError):
                    NativeLZSSChainV15(invalid)
        self.assertEqual(DEPTHS, (1, 2, 4, 8, 16, 32, 64))

    def test_truncated_payload_is_rejected(self):
        raw = self._corpus()
        payload = NativeLZSSChainV15(8).compress(raw)
        with self.assertRaises(Exception):
            NativeLZSSChainV15(8).decompress(payload[:-1], len(raw))


if __name__ == "__main__":
    unittest.main()

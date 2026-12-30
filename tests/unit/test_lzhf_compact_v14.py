from __future__ import annotations

import random
import unittest

from nce.native.lzhf_native_v13 import NativeLZHFCodecV13
from nce.native.lzhf_compact_v14 import (
    NHL1_MAGIC,
    NHL2_MAGIC,
    NativeLZHFCompactV14,
    TABLE_BYTES,
    _decode_sparse_table,
    _encode_sparse_table,
)


class NativeLZHFCompactV14Tests(unittest.TestCase):
    def test_sparse_table_roundtrip_and_expected_size(self):
        table = bytes([0] * 240 + [3, 4, 5, 0] + [0] * 282 + [2, 0, 7])
        encoded = _encode_sparse_table(table)
        self.assertEqual(_decode_sparse_table(encoded), table)
        with self.assertRaises(ValueError):
            _decode_sparse_table(encoded[:-1])

    def test_repetitive_input_uses_compact_header_and_roundtrips(self):
        raw = b"A" * 65536
        baseline = NativeLZHFCodecV13()
        compact = NativeLZHFCompactV14(baseline)
        old_stream = baseline.compress(raw)
        new_stream = compact.compress(raw)

        self.assertTrue(old_stream.startswith(NHL1_MAGIC))
        self.assertTrue(new_stream.startswith(NHL2_MAGIC))
        self.assertLess(len(new_stream), len(old_stream))
        self.assertEqual(compact.decompress(new_stream, len(raw)), raw)

    def test_rle_expansion_keeps_legacy_nhl1(self):
        table = bytes(1 if index % 2 == 0 else 0 for index in range(TABLE_BYTES))
        self.assertGreater(len(_encode_sparse_table(table)), TABLE_BYTES)
        legacy_stream = NHL1_MAGIC + table + b"test-bitstream"

        class FixedLegacyCodec:
            def compress(self, raw):
                return legacy_stream

            def decompress(self, encoded, expected_size):
                return encoded

        compact = NativeLZHFCompactV14(FixedLegacyCodec())
        self.assertEqual(compact.compress(b"input"), legacy_stream)

    def test_compact_decoder_reads_legacy_nhl1(self):
        raw = (b"legacy NCE LZHF stream must remain readable.\n" * 512)
        baseline = NativeLZHFCodecV13()
        compact = NativeLZHFCompactV14(baseline)
        legacy = baseline.compress(raw)
        self.assertEqual(compact.decompress(legacy, len(raw)), raw)

    def test_compact_header_corruption_is_rejected(self):
        compact = NativeLZHFCompactV14()
        malformed = (
            b"NHL2",
            b"NHL2\x00\x00",
            b"NHL2\xff\xff",
            b"NHL2\x01\x00\x80",
        )
        for payload in malformed:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    compact.decompress(payload, 32)

    def test_zero_length_expected_output_is_supported_for_legacy(self):
        compact = NativeLZHFCompactV14()
        encoded = compact.compress(b"")
        self.assertEqual(compact.decompress(encoded, 0), b"")


if __name__ == "__main__":
    unittest.main()

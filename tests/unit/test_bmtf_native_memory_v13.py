from __future__ import annotations

import unittest
from unittest.mock import patch

from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14
from nce.core.combined_v13 import encode_prepared


class _FakeBMTF:
    def __init__(self):
        self.seen_type = None

    def transform(self, data):
        self.seen_type = type(data)
        return b"NBM1-prefix", b"mtf-bytes"


class _FakeLZHF:
    def compress(self, data):
        if data != b"mtf-bytes":
            raise AssertionError("unexpected transformed data")
        return b"packed"


class NativeBMTFMemoryIntegrationTests(unittest.TestCase):
    def test_bytearray_buffer_is_a_view_not_a_copy(self):
        source = bytearray(b"NCE-memory-view")
        view = NativeBMTFMemoryV14._buffer(source)
        self.assertEqual(bytes(view[:len(source)]), bytes(source))
        source[0] = ord("X")
        self.assertEqual(view[0], ord("X"))

    def test_bytearray_transform_roundtrips_exactly(self):
        codec = NativeBMTFMemoryV14()
        source = bytearray((index * 17 + index // 13) & 0xFF for index in range(4096))
        original = bytes(source)
        prefix, transformed = codec.transform(source)
        self.assertEqual(source, bytearray(original))
        raw_size = int.from_bytes(prefix[4:8], "little")
        primary = int.from_bytes(prefix[8:12], "little")
        self.assertEqual(codec.inverse(transformed, raw_size, primary), original)

    def test_ncb1_intermediate_uses_writable_buffer(self):
        fake_bmtf = _FakeBMTF()
        prepared = (b"NWD1-dictionary", b"transformed-word-data")
        with patch("nce.core.combined_v13.NativeBMTFMemoryV14", return_value=fake_bmtf):
            result = encode_prepared(512, prepared, _FakeLZHF())
        self.assertIsInstance(result, bytes)
        self.assertEqual(result[:4], b"NCB1")
        self.assertIs(fake_bmtf.seen_type, bytearray)


if __name__ == "__main__":
    unittest.main()

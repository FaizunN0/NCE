from __future__ import annotations

from dataclasses import replace
import unittest

from nce.experiments.hybrid_selector_v1 import (
    HybridSelectionError,
    decode_selected,
    select_chunk,
)


def _rle_encode(raw: bytes) -> bytes:
    out = bytearray(b"R")
    index = 0
    while index < len(raw):
        value = raw[index]
        count = 1
        while index + count < len(raw) and raw[index + count] == value and count < 255:
            count += 1
        out.extend((count, value))
        index += count
    return bytes(out)


def _rle_decode(data: bytes, expected_size: int) -> bytes:
    if not data.startswith(b"R") or len(data) % 2 != 1:
        raise ValueError("invalid test transform")
    out = bytearray()
    for index in range(1, len(data), 2):
        out.extend(bytes((data[index + 1],)) * data[index])
    if len(out) != expected_size:
        raise ValueError("test transform size mismatch")
    return bytes(out)


class HybridSelectorTests(unittest.TestCase):
    @staticmethod
    def identity_encode(data: bytes) -> bytes:
        return data

    @staticmethod
    def identity_decode(data: bytes, expected_size: int) -> bytes:
        if len(data) != expected_size:
            raise ValueError("identity size mismatch")
        return data

    def test_drawing_wins_when_complete_candidate_is_smaller(self):
        raw = b"A" * 4096
        selection = select_chunk(
            raw,
            self.identity_encode,
            drawing_encode=_rle_encode,
            drawing_overhead_bytes=4,
        )
        self.assertEqual(selection.strategy, "drawing+nce")
        self.assertLess(selection.selected_payload_bytes, selection.baseline_payload_bytes)
        restored = decode_selected(
            selection,
            self.identity_decode,
            drawing_decode=_rle_decode,
        )
        self.assertEqual(restored, raw)

    def test_nce_wins_when_drawing_expands_data(self):
        raw = bytes(range(256)) * 8
        selection = select_chunk(
            raw,
            self.identity_encode,
            drawing_encode=lambda data: b"X" + data,
        )
        self.assertEqual(selection.strategy, "nce")
        self.assertEqual(selection.saved_bytes, 0)
        self.assertEqual(
            decode_selected(selection, self.identity_decode),
            raw,
        )

    def test_tie_prefers_direct_nce(self):
        raw = b"identical candidate"
        selection = select_chunk(
            raw,
            self.identity_encode,
            drawing_encode=lambda data: data,
            drawing_overhead_bytes=0,
        )
        self.assertEqual(selection.strategy, "nce")

    def test_unavailable_drawing_falls_back_to_nce(self):
        raw = b"not eligible"
        selection = select_chunk(
            raw,
            self.identity_encode,
            drawing_encode=lambda data: None,
        )
        self.assertEqual(selection.strategy, "nce")
        self.assertIsNone(selection.drawing_candidate_bytes)

    def test_checksum_mismatch_is_rejected(self):
        raw = b"A" * 512
        selection = select_chunk(raw, self.identity_encode, drawing_encode=_rle_encode)
        corrupted = replace(selection, source_crc32=selection.source_crc32 ^ 1)
        with self.assertRaises(HybridSelectionError):
            decode_selected(
                corrupted,
                self.identity_decode,
                drawing_decode=_rle_decode,
            )

    def test_drawing_decode_is_required_for_selected_drawing(self):
        raw = b"A" * 1024
        selection = select_chunk(raw, self.identity_encode, drawing_encode=_rle_encode)
        with self.assertRaises(HybridSelectionError):
            decode_selected(selection, self.identity_decode)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

from dataclasses import replace
import unittest

from nce.experiments import math_delta_v1, context_predictor_transform_v1
from nce.experiments.multi_transform_selector_v1 import (
    MultiTransformError,
    TransformSpec,
    decode_selected,
    select_chunk,
)


def rle_encode(raw: bytes) -> bytes:
    out = bytearray()
    index = 0
    while index < len(raw):
        value = raw[index]
        count = 1
        while index + count < len(raw) and raw[index + count] == value and count < 255:
            count += 1
        out.extend((count, value))
        index += count
    return bytes(out)


def rle_decode(data: bytes, expected_size: int) -> bytes:
    if len(data) % 2:
        raise ValueError("truncated RLE fixture")
    out = bytearray()
    for index in range(0, len(data), 2):
        count, value = data[index:index + 2]
        if count == 0:
            raise ValueError("zero RLE run")
        out.extend(bytes((value,)) * count)
    if len(out) != expected_size:
        raise ValueError("RLE fixture size mismatch")
    return bytes(out)


def delta_spec(order: int) -> TransformSpec:
    return TransformSpec(
        name=f"delta{order}",
        encode=lambda data: math_delta_v1.encode(data, order=order),
        decode=lambda data, size: math_delta_v1.decode(data, order=order, expected_size=size),
        descriptor_bytes=4,
        complexity_rank=order,
    )


class MultiTransformSelectorTests(unittest.TestCase):
    def test_math_delta_transform_wins_on_predictable_modular_sequence(self):
        raw = bytes((3 * index * index + 7 * index + 9) & 0xFF for index in range(8192))
        selection = select_chunk(raw, rle_encode, [delta_spec(1), delta_spec(2)])
        self.assertEqual(selection.strategy, "delta2")
        self.assertLess(selection.selected_payload_bytes, selection.baseline_payload_bytes)
        self.assertEqual(
            decode_selected(selection, rle_decode, {
                "delta1": lambda data, size: math_delta_v1.decode(data, order=1, expected_size=size),
                "delta2": lambda data, size: math_delta_v1.decode(data, order=2, expected_size=size),
            }),
            raw,
        )
        selected_rows = [item.name for item in selection.candidates if item.selected]
        self.assertEqual(selected_rows, ["delta2"])

    def test_context_order1_wins_on_repeating_two_byte_context(self):
        raw = b"AB" * 8192
        spec = TransformSpec(
            "Context1",
            lambda data: context_predictor_transform_v1.encode(data, order=1),
            lambda data, size: context_predictor_transform_v1.decode(data, order=1, expected_size=size),
            descriptor_bytes=4,
            complexity_rank=4,
        )
        selection = select_chunk(raw, rle_encode, [spec])
        self.assertEqual(selection.strategy, "Context1")
        self.assertEqual(
            decode_selected(selection, rle_decode, {"Context1": spec.decode}),
            raw,
        )

    def test_context_order2_is_bounded_and_falls_back_above_cap(self):
        raw = b"ABC" * 30000
        spec = TransformSpec(
            "Context2",
            lambda data: context_predictor_transform_v1.encode(data, order=2),
            lambda data, size: context_predictor_transform_v1.decode(data, order=2, expected_size=size),
            descriptor_bytes=4,
            complexity_rank=5,
        )
        selection = select_chunk(raw, lambda data: data, [spec])
        self.assertEqual(selection.strategy, "NCE")
        row = next(item for item in selection.candidates if item.name == "Context2")
        self.assertIsNone(row.payload_bytes)

    def test_nce_fallback_when_transforms_do_not_win(self):
        raw = bytes(range(256)) * 4
        selection = select_chunk(raw, lambda data: data, [
            TransformSpec("identity-transform", lambda data: data, lambda data, size: data, 4)
        ])
        self.assertEqual(selection.strategy, "NCE")
        self.assertEqual(selection.saved_bytes, 0)
        self.assertEqual(decode_selected(selection, lambda data, size: data, {}), raw)

    def test_descriptor_bytes_are_included_in_selection(self):
        raw = b"same"
        selection = select_chunk(raw, lambda data: data, [
            TransformSpec("no-overhead", lambda data: b"x", lambda data, size: raw, 0),
            TransformSpec("large-overhead", lambda data: b"x", lambda data, size: raw, 100),
        ])
        self.assertEqual(selection.strategy, "no-overhead")
        self.assertEqual(selection.selected_payload_bytes, 1)

    def test_ineligible_transform_is_recorded_but_not_selected(self):
        raw = b"binary"
        selection = select_chunk(raw, lambda data: data, [
            TransformSpec("skip", lambda data: None, lambda data, size: data)
        ])
        row = next(item for item in selection.candidates if item.name == "skip")
        self.assertIsNone(row.payload_bytes)
        self.assertFalse(row.selected)
        self.assertEqual(selection.strategy, "NCE")

    def test_selected_transform_requires_registered_decoder(self):
        raw = bytes((3 * index * index + 7 * index + 9) & 0xFF for index in range(1024))
        selection = select_chunk(raw, rle_encode, [delta_spec(2)])
        self.assertEqual(selection.strategy, "delta2")
        with self.assertRaises(MultiTransformError):
            decode_selected(selection, rle_decode, {})

    def test_checksum_mismatch_is_rejected(self):
        raw = bytes((3 * index * index + 7 * index + 9) & 0xFF for index in range(1024))
        selection = select_chunk(raw, rle_encode, [delta_spec(1)])
        corrupted = replace(selection, source_crc32=selection.source_crc32 ^ 1)
        with self.assertRaises(MultiTransformError):
            decode_selected(corrupted, rle_decode, {
                "delta1": lambda data, size: math_delta_v1.decode(data, order=1, expected_size=size),
            })

    def test_duplicate_transform_names_are_rejected(self):
        transform = TransformSpec("same", lambda data: data, lambda data, size: data)
        with self.assertRaises(MultiTransformError):
            select_chunk(b"x", lambda data: data, [transform, transform])

    def test_unknown_transform_name_and_large_input_are_rejected(self):
        with self.assertRaises(MultiTransformError):
            TransformSpec("NCE", lambda data: data, lambda data, size: data)
        with self.assertRaises(MultiTransformError):
            select_chunk(b"x" * (4 * 1024 * 1024 + 1), lambda data: data, [])


if __name__ == "__main__":
    unittest.main()

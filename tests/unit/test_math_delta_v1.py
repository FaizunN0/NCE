from __future__ import annotations

import random
import unittest

from nce.experiments import math_delta_v1


class MathDeltaTests(unittest.TestCase):
    def test_roundtrip_empty_and_single_byte(self):
        for raw in (b"", b"\x00", b"\xff"):
            for order in (0, 1, 2):
                transformed = math_delta_v1.encode(raw, order=order)
                self.assertEqual(
                    math_delta_v1.decode(transformed, order=order, expected_size=len(raw)),
                    raw,
                )

    def test_roundtrip_random_binary_for_each_order(self):
        rng = random.Random(20261228)
        for size in (2, 3, 255, 4096, 32768):
            raw = bytes(rng.randrange(256) for _ in range(size))
            for order in (0, 1, 2):
                transformed = math_delta_v1.encode(raw, order=order)
                self.assertEqual(len(transformed), len(raw))
                self.assertEqual(
                    math_delta_v1.decode(transformed, order=order, expected_size=len(raw)),
                    raw,
                )

    def test_first_difference_turns_modular_arithmetic_progression_into_constant(self):
        raw = bytes((19 + index * 73) & 0xFF for index in range(8192))
        first = math_delta_v1.encode(raw, order=1)
        self.assertEqual(first[0], raw[0])
        self.assertTrue(all(value == 73 for value in first[1:]))
        self.assertEqual(math_delta_v1.decode(first, order=1), raw)

    def test_second_difference_turns_linear_progression_into_zero_tail(self):
        raw = bytes((19 + index * 73) & 0xFF for index in range(8192))
        second = math_delta_v1.encode(raw, order=2)
        self.assertEqual(second[0], raw[0])
        self.assertEqual(second[1], (73 - raw[0]) & 0xFF)
        self.assertTrue(all(value == 0 for value in second[2:]))
        self.assertEqual(math_delta_v1.decode(second, order=2), raw)

    def test_text_is_preserved_even_when_delta_does_not_help(self):
        raw = "Teks biasa, tanda baca, dan spasi.\n".encode("utf-8")
        for order in (1, 2):
            self.assertEqual(
                math_delta_v1.decode(math_delta_v1.encode(raw, order=order), order=order),
                raw,
            )

    def test_expected_size_and_order_validation(self):
        with self.assertRaises(math_delta_v1.MathDeltaError):
            math_delta_v1.decode(b"abc", order=1, expected_size=2)
        for order in (-1, 3, True):
            with self.assertRaises(math_delta_v1.MathDeltaError):
                math_delta_v1.encode(b"abc", order=order)

    def test_inspect_reports_reversible_variants(self):
        raw = bytes((index * 5 + 11) & 0xFF for index in range(512))
        report = math_delta_v1.inspect(raw)
        self.assertEqual(report["input_bytes"], len(raw))
        self.assertEqual([row["order"] for row in report["variants"]], [1, 2])
        self.assertTrue(all(row["roundtrip_exact"] for row in report["variants"]))


if __name__ == "__main__":
    unittest.main()

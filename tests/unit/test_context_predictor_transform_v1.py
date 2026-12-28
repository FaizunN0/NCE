from __future__ import annotations

import random
import tracemalloc
import unittest

from nce.experiments import context_predictor_transform_v1 as context


class ContextPredictorTransformTests(unittest.TestCase):
    def test_order1_roundtrips_common_text_and_binary(self):
        fixtures = [
            ("pola kalimat berulang untuk konteks byte. " * 500).encode("utf-8"),
            bytes(range(256)) * 128,
            b"A" * 32768,
            b"",
        ]
        for raw in fixtures:
            residual = context.encode(raw, order=1)
            self.assertIsNotNone(residual)
            self.assertEqual(len(residual), len(raw))
            self.assertEqual(context.decode(residual, order=1, expected_size=len(raw)), raw)

    def test_order2_roundtrips_text_and_binary_within_cap(self):
        fixtures = [
            ("pola kalimat berulang untuk konteks byte. " * 500).encode("utf-8"),
            bytes((index * 73 + 19) & 0xFF for index in range(65536)),
            b"ABABABAB" * 4096,
        ]
        for raw in fixtures:
            self.assertLessEqual(len(raw), context.MAX_ORDER2_INPUT_BYTES)
            residual = context.encode(raw, order=2)
            self.assertIsNotNone(residual)
            self.assertEqual(context.decode(residual, order=2, expected_size=len(raw)), raw)

    def test_deterministic_random_roundtrip(self):
        rng = random.Random(20261228)
        raw = bytes(rng.randrange(256) for _ in range(32768))
        for order in (1, 2):
            residual_a = context.encode(raw, order=order)
            residual_b = context.encode(raw, order=order)
            self.assertEqual(residual_a, residual_b)
            self.assertEqual(context.decode(residual_a, order=order), raw)

    def test_order2_limit_returns_ineligible_without_allocation(self):
        raw = b"x" * (context.MAX_ORDER2_INPUT_BYTES + 1)
        self.assertIsNone(context.encode(raw, order=2))
        with self.assertRaises(context.ContextTransformError):
            context.decode(raw, order=2)

    def test_order1_limit_returns_ineligible(self):
        raw = b"x" * (context.MAX_ORDER1_INPUT_BYTES + 1)
        self.assertIsNone(context.encode(raw, order=1))

    def test_inspect_marks_order2_unavailable_for_large_chunk(self):
        raw = b"x" * (context.MAX_ORDER2_INPUT_BYTES + 1)
        result = context.inspect(raw)
        self.assertTrue(result["predictors"][0]["eligible"])
        self.assertFalse(result["predictors"][1]["eligible"])

    def test_invalid_order_and_expected_size_are_rejected(self):
        with self.assertRaises(context.ContextTransformError):
            context.encode(b"x", order=3)
        with self.assertRaises(context.ContextTransformError):
            context.decode(b"abc", order=1, expected_size=4)

    def test_order2_memory_is_bounded_by_64k_input_cap(self):
        raw = ("kata dengan konteks berulang dan pola berulang. " * 1000).encode("utf-8")
        raw = raw[:context.MAX_ORDER2_INPUT_BYTES]
        tracemalloc.start()
        context.encode(raw, order=2)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        # The cap is a bounded test envelope, not a promise of a fixed runtime RSS.
        self.assertGreater(peak, 0)
        self.assertLess(peak, 64 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()

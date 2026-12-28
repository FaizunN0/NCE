from __future__ import annotations

import math
import unittest

from nce.experiments.math_model_v1 import (
    CandidateCost,
    MathModelError,
    analyze_bytes,
    choose_candidate,
    pareto_frontier,
)


class MathModelTests(unittest.TestCase):
    def test_empty_input_has_zero_entropy(self):
        result = analyze_bytes(b"")
        self.assertEqual(result["input_bytes"], 0)
        self.assertEqual(result["entropy_zero_order_bits_per_byte"], 0.0)
        self.assertEqual(result["profile"], "empty")

    def test_constant_input_has_zero_zero_order_entropy(self):
        result = analyze_bytes(b"A" * 8192)
        self.assertEqual(result["entropy_zero_order_bits_per_byte"], 0.0)
        self.assertEqual(result["entropy_first_order_bits_per_byte"], 0.0)
        self.assertEqual(result["run_count"], 1)
        self.assertEqual(result["longest_run_bytes"], 8192)
        self.assertEqual(result["profile"], "run-heavy")

    def test_uniform_byte_alphabet_approaches_eight_bits(self):
        result = analyze_bytes(bytes(range(256)) * 16)
        self.assertAlmostEqual(result["entropy_zero_order_bits_per_byte"], 8.0, places=7)
        self.assertEqual(result["symbol_count"], 256)

    def test_high_symbol_entropy_can_still_have_predictable_context(self):
        # The byte alphabet is uniform, but each previous byte has one successor.
        raw = bytes((index * 73 + 19) & 255 for index in range(32768))
        result = analyze_bytes(raw)
        self.assertAlmostEqual(result["entropy_zero_order_bits_per_byte"], 8.0, places=7)
        self.assertAlmostEqual(result["entropy_first_order_bits_per_byte"], 0.0, places=7)
        self.assertEqual(result["profile"], "context-structured")
        # Entropy-only H1 omits the transition table needed by a decoder.
        self.assertEqual(result["first_order_model_bytes_estimate"], 1)
        self.assertGreater(result["first_order_total_with_naive_table_estimate"], 1000)
        self.assertGreater(
            result["first_order_total_with_naive_table_estimate"],
            result["first_order_model_bytes_estimate"],
        )

    def test_patterned_text_is_classified_without_changing_source(self):
        raw = ("baris berulang dengan pola kata yang sama. " * 400).encode("utf-8")
        before = bytes(raw)
        result = analyze_bytes(raw)
        self.assertEqual(bytes(raw), before)
        self.assertEqual(result["input_bytes"], len(raw))
        self.assertLess(result["entropy_zero_order_bits_per_byte"], 8.0)
        self.assertIn(result["profile"], {
            "context-structured", "low-alphabet-or-repetitive", "mixed"
        })

    def test_pareto_frontier_removes_dominated_candidate(self):
        rows = [
            CandidateCost("baseline", 1000, 100, 100, 500, True),
            CandidateCost("smaller-slower", 700, 150, 120, 600, True),
            CandidateCost("dominated", 900, 200, 200, 700, True),
            CandidateCost("unverified", 100, 1, 1, 1, False),
        ]
        frontier = pareto_frontier(rows)
        self.assertEqual({item.name for item in frontier}, {"baseline", "smaller-slower"})

    def test_choose_candidate_minimizes_size_with_budgets(self):
        rows = [
            CandidateCost("fast", 900, 10, 10, 100, True),
            CandidateCost("small", 700, 50, 30, 250, True),
            CandidateCost("too-slow", 500, 500, 100, 200, True),
            CandidateCost("lossy", 100, 1, 1, 1, False),
        ]
        selected = choose_candidate(rows, max_encode_ns=100, max_memory_bytes=300)
        self.assertEqual(selected.name, "small")

    def test_choose_candidate_rejects_when_no_exact_option_fits(self):
        rows = [CandidateCost("unverified", 100, 1, 1, 1, False)]
        with self.assertRaises(MathModelError):
            choose_candidate(rows)

    def test_metrics_are_explicitly_estimates_not_size_guarantees(self):
        result = analyze_bytes(b"sample text " * 20)
        self.assertIn("omit model storage", result["warning"])
        self.assertTrue(math.isfinite(result["first_order_model_bits_estimate"]))

    def test_negative_candidate_cost_is_rejected(self):
        with self.assertRaises(MathModelError):
            CandidateCost("bad", -1, 0, 0, 0, True)


if __name__ == "__main__":
    unittest.main()

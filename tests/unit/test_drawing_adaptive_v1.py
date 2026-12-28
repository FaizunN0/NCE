from __future__ import annotations

import unittest

from nce.experiments import drawing_v1


class DrawingAdaptiveTests(unittest.TestCase):
    def test_adaptive_encoder_selects_smallest_complete_candidate(self):
        sentence = "aku suka susu di meja. Di meja ada susu putih. "
        raw = (sentence * 180 + "unik 🙂\n").encode("utf-8")
        payload, report = drawing_v1.encode_adaptive(raw)
        self.assertIsNotNone(payload)
        self.assertTrue(report["eligible"])
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)
        sizes = [row["encoded_bytes"] for row in report["candidates"]]
        self.assertEqual(report["selected_bytes"], min(sizes))
        self.assertEqual(len(report["candidates"]), drawing_v1.MAX_ADAPTIVE_RULES + 1)

    def test_adaptive_encoder_is_deterministic(self):
        raw = ("baris yang sama dan berulang. " * 500).encode("utf-8")
        payload_a, report_a = drawing_v1.encode_adaptive(raw)
        payload_b, report_b = drawing_v1.encode_adaptive(raw)
        self.assertEqual(payload_a, payload_b)
        self.assertEqual(report_a, report_b)

    def test_stable_v1_default_keeps_two_rule_behavior(self):
        raw = ("meja gelas susu meja gelas susu. " * 80).encode("utf-8")
        self.assertEqual(
            drawing_v1.encode(raw),
            drawing_v1.encode(raw, max_rules=drawing_v1.MAX_RULES),
        )

    def test_adaptive_budget_is_bounded(self):
        raw = b"repeated words repeated words " * 20
        with self.assertRaises(ValueError):
            drawing_v1.encode(raw, max_rules=drawing_v1.MAX_ADAPTIVE_RULES + 1)
        with self.assertRaises(ValueError):
            drawing_v1.encode_adaptive(raw, max_rules=drawing_v1.MAX_ADAPTIVE_RULES + 1)

    def test_default_two_rule_stream_keeps_v1_header(self):
        raw = ("kata kata meja meja susu susu. " * 80).encode("utf-8")
        payload = drawing_v1.encode(raw)
        self.assertIsNotNone(payload)
        fields = drawing_v1._HEADER.unpack_from(payload)
        self.assertEqual(fields[1], drawing_v1.VERSION)
        self.assertLessEqual(fields[7], drawing_v1.MAX_RULES)
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)

    def test_extended_grammar_uses_v2_and_roundtrips(self):
        words = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
        raw = ((words + ".\\n") * 200).encode("utf-8")
        payload = drawing_v1.encode(raw, max_rules=drawing_v1.MAX_ADAPTIVE_RULES)
        self.assertIsNotNone(payload)
        fields = drawing_v1._HEADER.unpack_from(payload)
        self.assertGreater(fields[7], drawing_v1.MAX_RULES)
        self.assertEqual(fields[1], drawing_v1.ADAPTIVE_VERSION)
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)

    def test_v1_header_cannot_claim_extended_rule_count(self):
        words = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
        raw = ((words + ".\\n") * 200).encode("utf-8")
        payload = drawing_v1.encode(raw, max_rules=drawing_v1.MAX_ADAPTIVE_RULES)
        self.assertIsNotNone(payload)
        broken = bytearray(payload)
        broken[4] = drawing_v1.VERSION
        with self.assertRaises(drawing_v1.DrawingError):
            drawing_v1.decode(bytes(broken), len(raw))

    def test_adaptive_encoder_reports_ineligible_binary(self):
        payload, report = drawing_v1.encode_adaptive(b"\xff\x00")
        self.assertIsNone(payload)
        self.assertFalse(report["eligible"])

    def test_zero_rule_budget_remains_lossless(self):
        raw = ("kata unik " * 30 + "🙂").encode("utf-8")
        payload = drawing_v1.encode(raw, max_rules=0)
        self.assertIsNotNone(payload)
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)


if __name__ == "__main__":
    unittest.main()

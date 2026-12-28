from __future__ import annotations

import unittest

from nce.experiments import drawing_v1


class DrawingAdaptiveV2Tests(unittest.TestCase):
    def test_wide_search_selects_smallest_complete_payload(self):
        words = " ".join(f"token{i:02d}" for i in range(36))
        raw = ((words + ".\n") * 90).encode("utf-8")
        payload, report = drawing_v1.encode_adaptive_v2(raw)
        self.assertIsNotNone(payload)
        self.assertTrue(report["eligible"])
        self.assertTrue(report["tokenized_once"])
        self.assertTrue(report["incremental_grammar_search"])
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)
        sizes = [row["encoded_bytes"] for row in report["candidates"]]
        self.assertEqual(report["selected_bytes"], min(sizes))

    def test_extended_search_emits_v3_when_more_than_eight_rules_win(self):
        words = " ".join(f"segment{i:02d}" for i in range(40))
        raw = ((words + ".\n") * 120).encode("utf-8")
        payload, report = drawing_v1.encode_adaptive_v2(raw)
        self.assertIsNotNone(payload)
        self.assertGreater(report["selected_rule_count"], 8)
        self.assertEqual(report["selected_format_version"], drawing_v1.DRAWING_V3_VERSION)
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)

    def test_v2_encoder_is_deterministic(self):
        raw = ("struktur berulang dan kata yang sama. " * 400).encode("utf-8")
        a, report_a = drawing_v1.encode_adaptive_v2(raw)
        b, report_b = drawing_v1.encode_adaptive_v2(raw)
        self.assertEqual(a, b)
        self.assertEqual(report_a, report_b)

    def test_legacy_adaptive_still_uses_existing_rule_limit(self):
        raw = ("alpha beta gamma delta. " * 150).encode("utf-8")
        payload, report = drawing_v1.encode_adaptive(raw)
        self.assertIsNotNone(payload)
        self.assertLessEqual(report["selected_rule_count"], drawing_v1.MAX_ADAPTIVE_RULES)
        self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)

    def test_v3_header_rejects_excess_rules_under_v2_version(self):
        words = " ".join(f"word{i:02d}" for i in range(40))
        raw = ((words + ".\n") * 100).encode("utf-8")
        payload, report = drawing_v1.encode_adaptive_v2(raw)
        self.assertIsNotNone(payload)
        self.assertEqual(report["selected_format_version"], drawing_v1.DRAWING_V3_VERSION)
        broken = bytearray(payload)
        broken[4] = drawing_v1.ADAPTIVE_VERSION
        with self.assertRaises(drawing_v1.DrawingError):
            drawing_v1.decode(bytes(broken), len(raw))

    def test_v2_rejects_binary_and_enforces_search_bound(self):
        payload, report = drawing_v1.encode_adaptive_v2(b"\xff\x00")
        self.assertIsNone(payload)
        self.assertFalse(report["eligible"])
        with self.assertRaises(ValueError):
            drawing_v1.encode_adaptive_v2(
                b"abc", max_rules=drawing_v1.MAX_DRAWING_V3_RULES + 1
            )


if __name__ == "__main__":
    unittest.main()

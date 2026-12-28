from __future__ import annotations

import struct
import unittest

from nce.experiments import drawing_pattern_v1


class DrawingPatternV1Tests(unittest.TestCase):
    def test_structured_log_templates_reconstruct_exact_bytes(self):
        rows = []
        for index in range(180):
            rows.append(
                f"2026-12-28T20:{index % 60:02d}:00Z INFO "
                f"worker={index % 4} request=0000{index:04x} "
                f"event=chunk_complete result=verified bytes={262144 + index}\n"
            )
        raw = "".join(rows).encode("utf-8")
        payload, report = drawing_pattern_v1.encode_with_report(raw, profile="balanced")
        self.assertIsNotNone(payload)
        self.assertGreater(report["template_count"], 0)
        self.assertGreater(report["painted_lines"], 0)
        self.assertLess(len(payload), len(raw))
        self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_profiles_keep_exactness_and_record_painter_id(self):
        raw = (b"worker=1 event=verified size=128\n"
               b"worker=2 event=verified size=256\n") * 20
        for profile, profile_id in (("fast", 1), ("balanced", 2), ("master", 3)):
            with self.subTest(profile=profile):
                payload = drawing_pattern_v1.encode(raw, profile=profile)
                if payload is not None:
                    self.assertEqual(struct.unpack_from("<B", payload, 5)[0], profile_id)
                    self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_master_detects_mixed_alphanumeric_identifier(self):
        raw = (
            "record id=reqA100001 status=ok code=2026\n"
            "record id=reqB100002 status=ok code=2027\n"
        ).encode("utf-8") * 40
        payload, report = drawing_pattern_v1.encode_with_report(raw, profile="master")
        self.assertIsNotNone(payload)
        self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)
        self.assertEqual(report["profile"], "master")

    def test_exact_repeated_lines_can_be_painted_without_slots(self):
        raw = (b"same stable record without changing any field\n" * 40)
        payload, report = drawing_pattern_v1.encode_with_report(raw)
        self.assertIsNotNone(payload)
        self.assertGreater(report["painted_lines"], 0)
        self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_binary_and_empty_input_bypass(self):
        for raw in (b"", b"\xff\x00\x01"):
            payload, report = drawing_pattern_v1.encode_with_report(raw)
            self.assertIsNone(payload)
            self.assertFalse(report["eligible"])

    def test_unknown_profile_and_header_corruption_rejected(self):
        with self.assertRaises(ValueError):
            drawing_pattern_v1.encode(b"x\n", profile="magic")
        raw = b"worker=1 result=ok\nworker=2 result=ok\n" * 20
        payload = drawing_pattern_v1.encode(raw)
        self.assertIsNotNone(payload)
        broken = bytearray(payload)
        broken[5] = 99
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(bytes(broken), len(raw))

    def test_columnar_layout_roundtrips_mixed_templates_and_literals(self):
        rows = [
            f"event=write worker={index % 7} bytes={4096 + index} request=reqA{100000 + index}\n"
            for index in range(140)
        ]
        rows += [
            f"status=flush shard={index % 5} code={200 + index % 3}\n"
            for index in range(80)
        ]
        rows.insert(17, "one-off literal with spaces and punctuation!\r\n")
        rows.insert(91, "Unicode residual: Pacitan — teks tetap persis.\n")
        raw = "".join(rows).encode("utf-8")
        payload, report = drawing_pattern_v1.encode_with_report(
            raw, profile="master", layout="columnar"
        )
        self.assertIsNotNone(payload)
        self.assertEqual(report["layout"], "columnar")
        self.assertEqual(report["wire_version"], 2)
        self.assertEqual(struct.unpack_from("<B", payload, 4)[0], 2)
        self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_constant_numeric_fields_are_folded_into_template(self):
        rows = [
            f"event=flush code=200 worker={index % 5} bytes={1024 + index}\n"
            for index in range(60)
        ]
        raw = "".join(rows).encode("utf-8")
        for layout in ("interleaved", "columnar"):
            with self.subTest(layout=layout):
                payload, report = drawing_pattern_v1.encode_with_report(
                    raw, profile="balanced", layout=layout
                )
                self.assertIsNotNone(payload)
                self.assertGreater(report["constant_slots_literalized"], 0)
                self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_balanced_and_master_detect_categorical_word_slots(self):
        rows = [
            (
                f'{{"level":"{("INFO", "WARN", "DEBUG")[index % 3]}",'
                f'"status":"{("complete", "queued", "verified", "完了", "готово")[index % 5]}",'
                f'"service":"nce-core","region":"{("east", "west")[index % 2]}",'
                f'"sequence":{index}}}\n'
            )
            for index in range(90)
        ]
        raw = "".join(rows).encode("utf-8")
        for profile in ("balanced", "master"):
            for layout, expected_version in (("interleaved", 3), ("columnar", 4)):
                with self.subTest(profile=profile, layout=layout):
                    payload, report = drawing_pattern_v1.encode_with_report(
                        raw, profile=profile, layout=layout, categorical_words=True
                    )
                    self.assertIsNotNone(payload, report)
                    self.assertGreater(report["categorical_word_slots"], 0)
                    self.assertEqual(report["wire_version"], expected_version)
                    self.assertIn(
                        "word-v3" if layout == "interleaved" else "word-v4",
                        report["algorithm"],
                    )
                    self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_categorical_words_are_disabled_by_default(self):
        rows = [
            f'{{"level":"{("INFO", "WARN")[index % 2]}","sequence":{index}}}\n'
            for index in range(50)
        ]
        raw = "".join(rows).encode("utf-8")
        for layout, expected_version in (("interleaved", 1), ("columnar", 2)):
            with self.subTest(layout=layout):
                payload, report = drawing_pattern_v1.encode_with_report(
                    raw, profile="balanced", layout=layout
                )
                self.assertIsNotNone(payload)
                self.assertEqual(report["categorical_words_enabled"], False)
                self.assertEqual(report["categorical_word_slots"], 0)
                self.assertEqual(report["wire_version"], expected_version)
                self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_word_slot_wire_version_is_required(self):
        rows = [
            f'{{"level":"{("INFO", "WARN")[index % 2]}","sequence":{index}}}\n'
            for index in range(50)
        ]
        raw = "".join(rows).encode("utf-8")
        payload = drawing_pattern_v1.encode(raw, profile="balanced", categorical_words=True)
        self.assertIsNotNone(payload)
        self.assertEqual(payload[4], 3)
        legacy = bytearray(payload)
        legacy[4] = 1
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(bytes(legacy), len(raw))

    def test_columnar_numeric_delta_preserves_width_and_exact_bytes(self):
        rows = [
            f"event={('alpha', 'beta', 'gamma')[index % 3]} sequence={index:06d} bytes={262144 + index * 17:08d}\n"
            for index in range(140)
        ]
        raw = "".join(rows).encode("ascii")
        for categorical_words, expected_version in ((False, 5), (True, 6)):
            payload, report = drawing_pattern_v1.encode_with_report(
                raw, profile="balanced", layout="columnar",
                categorical_words=categorical_words, numeric_deltas=True,
            )
            self.assertIsNotNone(payload, report)
            self.assertEqual(report["wire_version"], expected_version)
            self.assertGreater(report["delta_digit_columns"], 0)
            self.assertTrue(report["numeric_deltas_enabled"])
            self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_numeric_delta_width_gate_falls_back_to_literal_slots(self):
        numbers = [8 + (index % 3) for index in range(35)] + [
            1000 + index for index in range(35)
        ]
        rows = [f"sequence={number} bytes={number * 17}\\n" for number in numbers]
        raw = "".join(rows).encode("ascii")
        payload, report = drawing_pattern_v1.encode_with_report(
            raw, profile="balanced", layout="columnar", numeric_deltas=True
        )
        self.assertIsNotNone(payload)
        self.assertEqual(report["delta_digit_columns"], 0)
        self.assertEqual(report["wire_version"], 2)
        self.assertEqual(drawing_pattern_v1.decode(payload, len(raw)), raw)

    def test_numeric_delta_truncated_and_corrupted_streams_are_rejected(self):
        rows = [f"sequence={index:06d} bytes={100000 + index:07d}\\n" for index in range(100)]
        raw = "".join(rows).encode("ascii")
        payload = drawing_pattern_v1.encode(
            raw, profile="balanced", layout="columnar", numeric_deltas=True
        )
        self.assertIsNotNone(payload)
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(payload[:-1], len(raw))
        corrupted = bytearray(payload)
        corrupted[-1] ^= 0x01
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(bytes(corrupted), len(raw))

    def test_numeric_delta_is_disabled_by_default_and_interleaved(self):
        rows = [f"sequence={index:06d} bytes={100000 + index}\n" for index in range(100)]
        raw = "".join(rows).encode("ascii")
        normal, normal_report = drawing_pattern_v1.encode_with_report(raw, layout="columnar")
        interleaved, interleaved_report = drawing_pattern_v1.encode_with_report(
            raw, layout="interleaved", numeric_deltas=True
        )
        self.assertIsNotNone(normal)
        self.assertIsNotNone(interleaved)
        self.assertEqual(normal_report["wire_version"], 2)
        self.assertFalse(normal_report["numeric_deltas_enabled"])
        self.assertEqual(interleaved_report["wire_version"], 1)
        self.assertEqual(interleaved_report["delta_digit_columns"], 0)
        self.assertEqual(drawing_pattern_v1.decode(normal, len(raw)), raw)
        self.assertEqual(drawing_pattern_v1.decode(interleaved, len(raw)), raw)

    def test_delta_digit_version_rejects_unsupported_slot_kind(self):
        rows = [f"sequence={index:06d} bytes={100000 + index}\n" for index in range(100)]
        raw = "".join(rows).encode("ascii")
        payload = drawing_pattern_v1.encode(
            raw, profile="balanced", layout="columnar", numeric_deltas=True
        )
        self.assertIsNotNone(payload)
        self.assertEqual(payload[4], 5)
        legacy = bytearray(payload)
        legacy[4] = 2
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(bytes(legacy), len(raw))

    def test_columnar_corruption_and_trailing_bytes_are_rejected(self):
        raw = (b"event=write worker=1 bytes=4096\n" * 30)
        payload = drawing_pattern_v1.encode(raw, layout="columnar")
        self.assertIsNotNone(payload)
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(payload + b"\x00", len(raw))
        broken = bytearray(payload)
        broken[-1] ^= 0x01
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(bytes(broken), len(raw))

    def test_trailing_bytes_and_wrong_size_are_rejected(self):
        raw = b"worker=1 result=ok\nworker=2 result=ok\n" * 20
        payload = drawing_pattern_v1.encode(raw)
        self.assertIsNotNone(payload)
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(payload + b"\x00", len(raw))
        with self.assertRaises(drawing_pattern_v1.DrawingPatternError):
            drawing_pattern_v1.decode(payload, len(raw) + 1)


if __name__ == "__main__":
    unittest.main()

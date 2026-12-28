from __future__ import annotations

import random
import unittest

from nce.experiments import drawing_v1


SAMPLE = (
    "aku suka susu di meja. Di meja diletakkan susu putih. "
    "Aku meminum susu tersebut di gelas. Di gelas ada sebuah tanda "
    "yang bergambar meja"
).encode("utf-8")


class DrawingV1Tests(unittest.TestCase):
    def test_user_example_roundtrip_and_structure_map(self):
        payload = drawing_v1.encode(SAMPLE)
        self.assertIsNotNone(payload)
        self.assertEqual(drawing_v1.decode(payload, len(SAMPLE)), SAMPLE)
        view = drawing_v1.inspect(SAMPLE)
        self.assertIn("meja", view["unique_words"])
        self.assertIn("susu", view["unique_words"])
        self.assertEqual(len(view["locative_edges"]), 4)
        self.assertEqual({edge["target"] for edge in view["locative_edges"]}, {"meja", "gelas"})

    def test_exact_whitespace_punctuation_case_and_unicode(self):
        cases = [
            b"A  A\tB\r\nC... A",
            "Di meja, di gelas; DI rak?".encode("utf-8"),
            "Kucing—kucing, kopi☕ dan nasi.\nulang ulang".encode("utf-8"),
            "\u200bspasi\u00160\nemoji 🙂🙂🙂".encode("utf-8"),
        ]
        for raw in cases:
            encoded = drawing_v1.encode(raw)
            self.assertIsNotNone(encoded)
            self.assertEqual(drawing_v1.decode(encoded, len(raw)), raw)

    def test_empty_input_roundtrip(self):
        payload = drawing_v1.encode(b"")
        self.assertIsNotNone(payload)
        self.assertEqual(drawing_v1.decode(payload, 0), b"")

    def test_binary_and_invalid_utf8_are_not_eligible(self):
        self.assertIsNone(drawing_v1.encode(b"\xff\x00\x01"))
        self.assertFalse(drawing_v1.inspect(b"\xff")["eligible"])

    def test_deterministic_output(self):
        raw = (SAMPLE + b"\n") * 25
        self.assertEqual(drawing_v1.encode(raw), drawing_v1.encode(raw))

    def test_roundtrip_random_repeated_text(self):
        rng = random.Random(20261228)
        words = ["meja", "gelas", "susu", "aku", "di", "putih", "tanda", "yang"]
        for _ in range(80):
            parts = []
            for _ in range(rng.randrange(1, 150)):
                parts.append(rng.choice(words))
                parts.append(rng.choice([" ", "  ", ", ", ". ", "\n"]))
            raw = "".join(parts).encode("utf-8")
            payload = drawing_v1.encode(raw)
            self.assertIsNotNone(payload)
            self.assertEqual(drawing_v1.decode(payload, len(raw)), raw)

    def test_decoder_rejects_truncation_and_bad_header(self):
        payload = drawing_v1.encode(SAMPLE)
        self.assertIsNotNone(payload)
        for broken in (payload[:8], payload[:-1], b"BAD!" + payload[4:]):
            with self.assertRaises(drawing_v1.DrawingError):
                drawing_v1.decode(broken, len(SAMPLE))

    def test_decoder_rejects_wrong_expected_size_and_trailing_bytes(self):
        payload = drawing_v1.encode(SAMPLE)
        with self.assertRaises(drawing_v1.DrawingError):
            drawing_v1.decode(payload, len(SAMPLE) + 1)
        with self.assertRaises(drawing_v1.DrawingError):
            drawing_v1.decode(payload + b"x", len(SAMPLE))


if __name__ == "__main__":
    unittest.main()

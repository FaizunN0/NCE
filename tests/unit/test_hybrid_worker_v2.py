from __future__ import annotations

import pickle
import unittest
from types import SimpleNamespace

from nce.experiments.hybrid_worker_v2 import (
    _compress_chunk_worker,
    compress_chunk_worker_v2,
)


class _FakeEngine:
    CODEC_RAW = 0
    CODEC_LZSS = 1
    CODEC_LZ_HUFFMAN = 2
    CODEC_WORD_LZ_HUFFMAN = 3
    CODEC_BMTF_LZ_HUFFMAN = 4
    CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN = 5

    def __init__(self, lzss=b"llll", huffman=b"hhhh"):
        self.lzss = lzss
        self.huffman = huffman
        self.native_codec = object()

    def _lzss_compress_backend(self, data, backend):
        return self.lzss

    def _lzhf_compress_backend(self, data, backend):
        return self.huffman

    def _get_native_lzhf_v13(self):
        return self.native_codec


class _FakeNative:
    def __init__(self, worddict=b"www", bmtf=b"bb", combined=b"c"):
        self.worddict = worddict
        self.bmtf = bmtf
        self.combined = combined
        self.calls = []

    def prepare_worddict(self, block):
        self.calls.append("prepare")
        return ("prefix", "transformed")

    def encode_worddict(self, prepared, codec, direct):
        self.calls.append("worddict")
        return self.worddict

    def encode_bmtf(self, block, codec, direct):
        self.calls.append("bmtf")
        return self.bmtf

    def encode_combined(self, raw_size, prepared, codec):
        self.calls.append("combined")
        return self.combined


class HybridWorkerMemoryTests(unittest.TestCase):
    def test_selects_smallest_candidate_without_changing_codec_priority(self):
        engine = _FakeEngine(lzss=b"L" * 8, huffman=b"H" * 7)
        native = _FakeNative(worddict=b"W" * 6, bmtf=b"B" * 5, combined=b"C" * 4)
        payload, codec, sample_fallback = _compress_chunk_worker(
            b"small test block", "native", engine, native
        )
        self.assertEqual(payload, b"C" * 4)
        self.assertEqual(codec, engine.CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN)
        self.assertFalse(sample_fallback)
        self.assertEqual(native.calls, ["prepare", "worddict", "bmtf", "combined"])

    def test_ties_keep_the_earlier_baseline_candidate(self):
        engine = _FakeEngine(lzss=b"same", huffman=b"same")
        native = _FakeNative(worddict=b"same", bmtf=b"same", combined=b"same")
        payload, codec, _ = _compress_chunk_worker(
            b"small test block", "native", engine, native
        )
        self.assertEqual(payload, b"same")
        self.assertEqual(codec, engine.CODEC_LZSS)

    def test_raw_fallback_is_preserved_when_all_codecs_expand(self):
        engine = _FakeEngine(lzss=b"L" * 80, huffman=b"H" * 90)
        native = _FakeNative(worddict=b"W" * 100, bmtf=b"B" * 110, combined=b"C" * 120)
        block = b"small test block"
        payload, codec, sample_fallback = _compress_chunk_worker(
            block, "native", engine, native
        )
        self.assertEqual(payload, block)
        self.assertEqual(codec, engine.CODEC_RAW)
        self.assertFalse(sample_fallback)

    def test_sample_filter_returns_raw_before_full_candidate_work(self):
        engine = _FakeEngine(lzss=b"X" * 2048, huffman=b"H")
        block = b"A" * 8192
        payload, codec, sample_fallback = _compress_chunk_worker(
            block, "python", engine
        )
        self.assertEqual(payload, block)
        self.assertEqual(codec, engine.CODEC_RAW)
        self.assertTrue(sample_fallback)

    def test_worker_entrypoint_is_pickleable(self):
        self.assertEqual(
            pickle.loads(pickle.dumps(compress_chunk_worker_v2)),
            compress_chunk_worker_v2,
        )

    def test_engine_loader_installs_memory_bounded_worker(self):
        from nce.core.engine_v13 import _compress_chunk_worker as installed_worker
        self.assertIs(installed_worker, compress_chunk_worker_v2)


if __name__ == "__main__":
    unittest.main()

"""Memory-bounded candidate selection for the native NCE chunk worker.

This keeps the legacy codec choice order and strict size comparisons, but does
not retain every candidate payload in a list while later codecs are running.
"""
from __future__ import annotations

import importlib
from typing import Callable


class _NativeAdapters:
    def __init__(self):
        from nce.native.worddict_native_v13 import NativeWordDictV13
        from nce.core.worddict_v13 import encode_prepared as encode_worddict
        from nce.core.bmtf_v13 import encode_candidate as encode_bmtf
        from nce.core.combined_v13 import encode_prepared as encode_combined

        self.prepare_worddict = lambda block: NativeWordDictV13().prepare(block)
        self.encode_worddict = encode_worddict
        self.encode_bmtf = encode_bmtf
        self.encode_combined = encode_combined


def _consider(best_payload: bytes, best_codec: int, candidate: bytes | None,
              candidate_codec: int) -> tuple[bytes, int]:
    if candidate is not None and len(candidate) < len(best_payload):
        return candidate, candidate_codec
    return best_payload, best_codec


def _compress_chunk_worker(
    block: bytes,
    codec_backend: str,
    engine,
    native_adapters=None,
) -> tuple[bytes, int, bool]:
    if len(block) >= 4096:
        sample_size = min(2048, len(block) // 3)
        starts = sorted({0, max(0, (len(block) - sample_size) // 2), len(block) - sample_size})
        sample_total = 0
        encoded_total = 0
        for start in starts:
            sample = block[start:start + sample_size]
            sample_total += len(sample)
            encoded_sample = engine._lzss_compress_backend(sample, codec_backend)
            encoded_total += len(encoded_sample)
            del encoded_sample, sample
        if encoded_total >= sample_total * 0.985:
            return block, engine.CODEC_RAW, True

    # Keep only the current best. The previous worker retained both baseline
    # payloads and every successful transform payload until min(candidates).
    best_payload = engine._lzss_compress_backend(block, codec_backend)
    best_codec = engine.CODEC_LZSS
    compressed_huffman = engine._lzhf_compress_backend(block, codec_backend)
    best_payload, best_codec = _consider(
        best_payload, best_codec, compressed_huffman, engine.CODEC_LZ_HUFFMAN
    )

    if codec_backend not in ("python", "python-fallback"):
        if native_adapters is None:
            native_adapters = _NativeAdapters()

        nwd_prepared = None
        try:
            nwd_prepared = native_adapters.prepare_worddict(block)
            worddict_payload = native_adapters.encode_worddict(
                nwd_prepared, engine._get_native_lzhf_v13(), compressed_huffman
            )
            best_payload, best_codec = _consider(
                best_payload, best_codec, worddict_payload,
                engine.CODEC_WORD_LZ_HUFFMAN
            )
            del worddict_payload
        except (UnicodeDecodeError, ValueError, RuntimeError):
            nwd_prepared = None

        try:
            bmtf_payload = native_adapters.encode_bmtf(
                block, engine._get_native_lzhf_v13(), compressed_huffman
            )
            best_payload, best_codec = _consider(
                best_payload, best_codec, bmtf_payload,
                engine.CODEC_BMTF_LZ_HUFFMAN
            )
            del bmtf_payload
        except ValueError:
            pass

        # The direct BMTF/NWD candidates have now used the Huffman baseline.
        # NCB1 needs only the prepared dictionary state, not that payload.
        del compressed_huffman
        try:
            combined_payload = native_adapters.encode_combined(
                len(block), nwd_prepared, engine._get_native_lzhf_v13()
            )
            best_payload, best_codec = _consider(
                best_payload, best_codec, combined_payload,
                engine.CODEC_COMBINED_DICT_BMTF_LZ_HUFFMAN
            )
            del combined_payload
        except (ValueError, RuntimeError):
            pass
        del nwd_prepared
    else:
        del compressed_huffman

    if len(best_payload) < len(block):
        return best_payload, best_codec, False
    return block, engine.CODEC_RAW, False


def compress_chunk_worker_v2(block: bytes, codec_backend: str = "python") -> tuple[bytes, int, bool]:
    """Drop-in worker entry point used by NCEWriter's bounded task queue."""
    engine = importlib.import_module("nce.core.engine_v13")
    return _compress_chunk_worker(block, codec_backend, engine)


__all__ = ["compress_chunk_worker_v2"]

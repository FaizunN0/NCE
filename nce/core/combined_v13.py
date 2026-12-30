#!/usr/bin/env python3
"""NCB1 combined codec: NWD1 word transform -> NBM1 BWT/MTF -> NHL1 LZHF.

All transforms are reversible and use the native C implementations when
available. The module is experimental and is selected only when its complete
chunk payload is smaller than other available candidates.
"""
from __future__ import annotations
import struct
from nce_lzhf_native_v13 import NativeLZHFCodecV13
from nce_worddict_native_v13 import NativeWordDictV13
from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14
from nce_bmtf_native_v13 import NativeBMTFV13

MAGIC = b"NCB1"
OUTER_HEADER = struct.Struct("<4sI")
PACKED_LENGTH = struct.Struct("<I")


def encode_prepared(raw_size: int, prepared, codec=None):
    """Encode NCB1 from an existing NWD1 prepared pair, avoiding re-tokenization."""
    if prepared is None:
        return None
    nwd_prefix, nwd_transformed = prepared
    if raw_size < 256 or raw_size > 4 * 1024 * 1024:
        return None
    codec = codec or NativeLZHFCodecV13()
    # Canonical intermediate NWD1 representation. Its decoder can validate
    # the dictionary and transformed payload lengths independently.
    # Build one writable intermediate buffer. Native BMTF can read this
    # bytearray directly, avoiding an additional full-size ctypes input copy.
    intermediate = bytearray(len(nwd_prefix) + 4 + len(nwd_transformed))
    prefix_size = len(nwd_prefix)
    intermediate[:prefix_size] = nwd_prefix
    struct.pack_into("<I", intermediate, prefix_size, len(nwd_transformed))
    intermediate[prefix_size + 4:] = nwd_transformed
    del prepared, nwd_prefix, nwd_transformed

    bmtf_prepared = NativeBMTFMemoryV14().transform(intermediate)
    del intermediate
    if bmtf_prepared is None:
        return None
    bmtf_prefix, mtf_rle = bmtf_prepared
    del bmtf_prepared
    packed = codec.compress(mtf_rle)
    del mtf_rle
    result = OUTER_HEADER.pack(MAGIC, raw_size) + bmtf_prefix + PACKED_LENGTH.pack(len(packed)) + packed
    del bmtf_prefix, packed
    return result


def encode_candidate(raw: bytes, codec=None):
    """Return an NCB1 payload, or None when NWD/BMTF cannot apply."""
    raw = bytes(raw)
    if len(raw) < 256 or len(raw) > 4 * 1024 * 1024:
        return None
    prepared = NativeWordDictV13().prepare(raw)
    return encode_prepared(len(raw), prepared, codec)


_NATIVE_NWD_DECODER_V14 = None
_NATIVE_NWD_DECODER_V14_FAILED = False


def _decode_nwd_intermediate_python(intermediate: bytes, expected_size: int) -> bytes:
    if len(intermediate) < 10 or intermediate[:4] != b"NWD1":
        raise ValueError("invalid NCB1 inner NWD1 header")
    count = struct.unpack_from("<H", intermediate, 4)[0]
    if count > 255:
        raise ValueError("invalid NCB1 dictionary count")
    pos = 6
    words: list[bytes] = []
    for _ in range(count):
        if pos + 2 > len(intermediate):
            raise ValueError("truncated NCB1 dictionary entry length")
        word_len = struct.unpack_from("<H", intermediate, pos)[0]
        pos += 2
        if word_len < 4 or pos + word_len > len(intermediate):
            raise ValueError("invalid NCB1 dictionary word")
        words.append(intermediate[pos:pos + word_len])
        pos += word_len
    if pos + 4 > len(intermediate):
        raise ValueError("missing NCB1 transformed length")
    transformed_len = struct.unpack_from("<I", intermediate, pos)[0]
    pos += 4
    if transformed_len != len(intermediate) - pos:
        raise ValueError("NCB1 transformed length mismatch")
    transformed = intermediate[pos:]
    output = bytearray()
    i = 0
    while i < len(transformed):
        b = transformed[i]
        i += 1
        if b == 0xFF:
            if i >= len(transformed):
                raise ValueError("truncated NCB1 dictionary reference")
            idx = transformed[i]
            i += 1
            if idx >= len(words):
                raise ValueError("invalid NCB1 dictionary reference")
            output.extend(words[idx])
        else:
            output.append(b)
        if len(output) > expected_size:
            raise ValueError("NCB1 decoded output exceeds declared size")
    if len(output) != expected_size:
        raise ValueError("NCB1 decoded size mismatch")
    return bytes(output)


def _decode_nwd_intermediate(intermediate: bytes, expected_size: int) -> bytes:
    """Use native C NWD1 expansion when available; retain strict Python fallback.

    Compilation/load failure selects the reference path. Once the C backend is
    available, malformed input errors are surfaced and are never masked by a
    more permissive fallback decoder.
    """
    global _NATIVE_NWD_DECODER_V14, _NATIVE_NWD_DECODER_V14_FAILED
    if not _NATIVE_NWD_DECODER_V14_FAILED and _NATIVE_NWD_DECODER_V14 is None:
        try:
            from nce_worddict_decode_native_v14 import NativeWordDictDecoderV14
            _NATIVE_NWD_DECODER_V14 = NativeWordDictDecoderV14()
        except Exception:
            _NATIVE_NWD_DECODER_V14_FAILED = True
    if _NATIVE_NWD_DECODER_V14 is not None:
        return _NATIVE_NWD_DECODER_V14.decode_intermediate(intermediate, expected_size)
    return _decode_nwd_intermediate_python(intermediate, expected_size)


def decode(encoded: bytes, expected_size: int, codec=None) -> bytes:
    encoded = bytes(encoded)
    if len(encoded) < 28 or encoded[:4] != MAGIC:
        raise ValueError("invalid NCB1 header")
    original_size = struct.unpack_from("<I", encoded, 4)[0]
    if original_size != expected_size or original_size > 4 * 1024 * 1024:
        raise ValueError("NCB1 original size mismatch or exceeds limit")
    # Embedded NBM1 prefix: magic, intermediate size, primary row, MTF/RLE size.
    bmtf_prefix = encoded[8:24]
    if bmtf_prefix[:4] != b"NBM1":
        raise ValueError("invalid NCB1 BMTF prefix")
    intermediate_size, primary, mtf_size = struct.unpack_from("<III", bmtf_prefix, 4)
    if intermediate_size > original_size * 4 + 1024 * 1024:
        raise ValueError("NCB1 intermediate size exceeds safety bound")
    if mtf_size > intermediate_size * 2 + 1024:
        raise ValueError("NCB1 MTF size exceeds safety bound")
    packed_size = struct.unpack_from("<I", encoded, 24)[0]
    if packed_size != len(encoded) - 28:
        raise ValueError("NCB1 packed length mismatch")
    codec = codec or NativeLZHFCodecV13()
    mtf_rle = codec.decompress(encoded[28:], mtf_size)
    intermediate = NativeBMTFV13().inverse(mtf_rle, intermediate_size, primary)
    return _decode_nwd_intermediate(intermediate, original_size)


__all__ = ["MAGIC", "encode_candidate", "decode"]

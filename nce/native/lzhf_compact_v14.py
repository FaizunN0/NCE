#!/usr/bin/env python3
"""Experimental sparse-table header wrapper for the NHL1 LZHF bitstream.

NHL2 stores the same 529 Huffman code-length bytes using a bounded zero-run
encoding. The Huffman bitstream is unchanged. The decoder accepts both NHL1
and NHL2; older NCE readers only understand NHL1 and cannot decode NHL2 yet.
"""
from __future__ import annotations

import struct

from nce.native.lzhf_native_v13 import NativeLZHFCodecV13

NHL1_MAGIC = b"NHL1"
NHL2_MAGIC = b"NHL2"
LITERAL_SYMBOLS = 513
DISTANCE_SYMBOLS = 16
TABLE_BYTES = LITERAL_SYMBOLS + DISTANCE_SYMBOLS
NHL1_HEADER_BYTES = 4 + TABLE_BYTES
NHL2_PREFIX_BYTES = 6
MAX_RLE_TABLE_BYTES = TABLE_BYTES * 2


class NativeLZHFCompactErrorV14(RuntimeError):
    """NHL2 header packing or decoding error."""


def _encode_sparse_table(table: bytes) -> bytes:
    if len(table) != TABLE_BYTES:
        raise ValueError("invalid LZHF code-length table size")
    output = bytearray()
    pos = 0
    while pos < len(table):
        if table[pos] == 0:
            end = pos + 1
            while end < len(table) and table[end] == 0 and end - pos < 128:
                end += 1
            output.append(0x80 | (end - pos - 1))
            pos = end
            continue

        end = pos + 1
        while end < len(table) and table[end] != 0 and end - pos < 128:
            end += 1
        output.append(end - pos - 1)
        output.extend(table[pos:end])
        pos = end
    return bytes(output)


def _decode_sparse_table(encoded: bytes) -> bytes:
    output = bytearray()
    pos = 0
    while pos < len(encoded):
        control = encoded[pos]
        pos += 1
        count = (control & 0x7F) + 1
        if control & 0x80:
            if len(output) + count > TABLE_BYTES:
                raise ValueError("NHL2 zero run exceeds Huffman table")
            output.extend(b"\x00" * count)
        else:
            if pos + count > len(encoded):
                raise ValueError("truncated NHL2 literal run")
            if len(output) + count > TABLE_BYTES:
                raise ValueError("NHL2 literal run exceeds Huffman table")
            output.extend(encoded[pos:pos + count])
            pos += count
    if len(output) != TABLE_BYTES:
        raise ValueError("NHL2 Huffman table has the wrong decoded size")
    return bytes(output)


class NativeLZHFCompactV14:
    """Use NHL2 when the Huffman table compresses; otherwise keep NHL1."""

    def __init__(self, base_codec: NativeLZHFCodecV13 | None = None):
        self.base_codec = base_codec or NativeLZHFCodecV13()

    def compress(self, raw: bytes) -> bytes:
        legacy = self.base_codec.compress(bytes(raw))
        if len(legacy) < NHL1_HEADER_BYTES or not legacy.startswith(NHL1_MAGIC):
            raise NativeLZHFCompactErrorV14("baseline LZHF returned an invalid NHL1 stream")

        table = legacy[4:NHL1_HEADER_BYTES]
        compact_table = _encode_sparse_table(table)
        if len(compact_table) + NHL2_PREFIX_BYTES >= TABLE_BYTES:
            return legacy

        candidate = (
            NHL2_MAGIC
            + struct.pack("<H", len(compact_table))
            + compact_table
            + legacy[NHL1_HEADER_BYTES:]
        )
        return candidate if len(candidate) < len(legacy) else legacy

    def decompress(self, encoded: bytes, expected_size: int) -> bytes:
        if expected_size < 0:
            raise ValueError("expected_size must be non-negative")
        encoded = bytes(encoded)
        if encoded.startswith(NHL1_MAGIC):
            return self.base_codec.decompress(encoded, expected_size)
        if len(encoded) < NHL2_PREFIX_BYTES or not encoded.startswith(NHL2_MAGIC):
            raise ValueError("invalid LZHF stream magic or truncated NHL2 header")

        table_size = struct.unpack_from("<H", encoded, 4)[0]
        if table_size == 0 or table_size > MAX_RLE_TABLE_BYTES:
            raise ValueError("invalid NHL2 code-length table size")
        table_end = NHL2_PREFIX_BYTES + table_size
        if table_end > len(encoded):
            raise ValueError("truncated NHL2 code-length table")
        table = _decode_sparse_table(encoded[NHL2_PREFIX_BYTES:table_end])
        legacy = NHL1_MAGIC + table + encoded[table_end:]
        return self.base_codec.decompress(legacy, expected_size)


__all__ = [
    "NHL1_MAGIC",
    "NHL2_MAGIC",
    "NativeLZHFCompactErrorV14",
    "NativeLZHFCompactV14",
]

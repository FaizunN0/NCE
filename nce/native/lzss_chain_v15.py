#!/usr/bin/env python3
"""Experimental native C LZSS v15 chain-search profiles.

The token stream remains byte-compatible with the v14 decoder. Search depth
changes only how many previous positions with the same three-byte key are
examined during encoding. Production v14 remains untouched.
"""
from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE_DIR = ROOT / "native" / "c" / "experiments"
SOURCE = NATIVE_DIR / "nce_lzss_chain_v15.c"
HEADER = NATIVE_DIR / "nce_lzss_chain_v15.h"
DEPTHS = (1, 2, 4, 8, 16, 32, 64)


class NativeLZSSChainErrorV15(RuntimeError):
    """Native LZSS chain-search build or runtime failure."""


def _paths(depth: int) -> tuple[Path, Path]:
    stem = f"libnce_lzss_chain_v15_d{depth}"
    library = NATIVE_DIR / f"{stem}.so"
    return library, library.with_suffix(".build.txt")


def build_native_lzss_chain_v15(
    chain_depth: int = 8, force_build: bool = False
) -> Path:
    if chain_depth not in DEPTHS:
        raise ValueError(f"chain_depth must be one of {DEPTHS}")
    if not SOURCE.is_file() or not HEADER.is_file():
        raise FileNotFoundError("NCE experimental LZSS v15 source/header missing")

    NATIVE_DIR.mkdir(parents=True, exist_ok=True)
    library, stamp = _paths(chain_depth)
    cc = os.environ.get("CC", "gcc")
    signature = "|".join((
        platform.platform(), platform.machine(), cc,
        str(SOURCE.stat().st_mtime_ns), str(HEADER.stat().st_mtime_ns),
        f"chain_depth={chain_depth}", "O3",
    ))
    if library.is_file() and stamp.is_file() and not force_build:
        try:
            if stamp.read_text(encoding="utf-8") == signature:
                return library
        except OSError:
            pass

    tmp = library.with_name(
        f"{library.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{library.suffix}"
    )
    cmd = [
        cc, "-O3", "-std=c11", "-Wall", "-Wextra", "-Wpedantic",
        "-fPIC", "-shared", f"-DNCE_LZSS_CHAIN_DEPTH={chain_depth}",
        str(SOURCE), "-o", str(tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode:
        tmp.unlink(missing_ok=True)
        raise NativeLZSSChainErrorV15(
            "LZSS chain profile compilation failed:\n" + proc.stdout + proc.stderr
        )
    os.replace(tmp, library)
    stamp_tmp = stamp.with_name(
        f"{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    stamp_tmp.write_text(signature, encoding="utf-8")
    os.replace(stamp_tmp, stamp)
    return library


class NativeLZSSChainV15:
    """Native v15 encoder with a v14-compatible LZSS decoder."""

    def __init__(self, chain_depth: int = 8, force_build: bool = False):
        if chain_depth not in DEPTHS:
            raise ValueError(f"chain_depth must be one of {DEPTHS}")
        self.chain_depth = chain_depth
        self.lib = ctypes.CDLL(str(build_native_lzss_chain_v15(chain_depth, force_build)))
        p8 = ctypes.POINTER(ctypes.c_uint8)
        pp8 = ctypes.POINTER(p8)
        psz = ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_lzss_compress_v15.argtypes = [p8, ctypes.c_size_t, pp8, psz]
        self.lib.nce_lzss_compress_v15.restype = ctypes.c_int
        self.lib.nce_lzss_decompress_v15.argtypes = [
            p8, ctypes.c_size_t, ctypes.c_size_t, pp8, psz
        ]
        self.lib.nce_lzss_decompress_v15.restype = ctypes.c_int
        self.lib.nce_lzss_free_v15.argtypes = [ctypes.c_void_p]

    @staticmethod
    def _buffer(data: bytes):
        return (
            (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
            if data else (ctypes.c_uint8 * 1)()
        )

    def compress(self, raw: bytes) -> bytes:
        raw = bytes(raw)
        src = self._buffer(raw)
        out = ctypes.POINTER(ctypes.c_uint8)()
        size = ctypes.c_size_t(0)
        rc = self.lib.nce_lzss_compress_v15(
            src, len(raw), ctypes.byref(out), ctypes.byref(size)
        )
        if rc:
            raise NativeLZSSChainErrorV15(f"native encoder returned {rc}")
        try:
            return ctypes.string_at(out, size.value)
        finally:
            self.lib.nce_lzss_free_v15(out)

    def decompress(self, encoded: bytes, expected_size: int) -> bytes:
        if expected_size < 0:
            raise ValueError("expected_size must be non-negative")
        encoded = bytes(encoded)
        src = self._buffer(encoded)
        out = ctypes.POINTER(ctypes.c_uint8)()
        size = ctypes.c_size_t(0)
        rc = self.lib.nce_lzss_decompress_v15(
            src, len(encoded), expected_size, ctypes.byref(out), ctypes.byref(size)
        )
        if rc:
            raise NativeLZSSChainErrorV15(f"native decoder returned {rc}")
        try:
            restored = ctypes.string_at(out, size.value)
        finally:
            self.lib.nce_lzss_free_v15(out)
        if len(restored) != expected_size:
            raise NativeLZSSChainErrorV15("native decoder returned wrong output size")
        return restored


__all__ = [
    "DEPTHS", "NativeLZSSChainErrorV15", "NativeLZSSChainV15",
    "build_native_lzss_chain_v15",
]

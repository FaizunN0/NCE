#!/usr/bin/env python3
"""Experimental NCE v1.4 LZHF encoder search-depth profiles.

The bitstream remains NHL1-compatible. Search depth affects only match finding
during encoding; any existing v1.3 decoder can decode every generated payload.
The production v1.3 wrapper and its depth-128 default remain untouched.
"""
from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "native" / "c" / "nce_lzhf_v13.c"
HEADER = ROOT / "native" / "c" / "nce_lzhf_v13.h"
DEPTHS = (64, 128, 256, 512, 1024)
NATIVE_DIR = ROOT / "native" / "c"


class NativeLZHFSearchErrorV14(RuntimeError):
    """LZHF search-profile compile or runtime failure."""


def _library_paths(depth: int) -> tuple[Path, Path]:
    stem = f"libnce_lzhf_v13_search{depth}"
    library = NATIVE_DIR / f"{stem}.so"
    return library, library.with_suffix(".build.txt")


def build_lzhf_search_v14(chain_depth: int = 128, force_build: bool = False) -> Path:
    if chain_depth not in DEPTHS:
        raise ValueError(f"chain_depth must be one of {DEPTHS}")
    if not SOURCE.is_file() or not HEADER.is_file():
        raise FileNotFoundError("NCE v1.3 LZHF C source/header missing")
    library, stamp = _library_paths(chain_depth)
    cc = os.environ.get("CC", "gcc")
    signature = "|".join((
        platform.platform(), platform.machine(), cc,
        str(SOURCE.stat().st_mtime_ns), str(HEADER.stat().st_mtime_ns),
        f"depth={chain_depth}", "lazy=1", "O3",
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
        "-fPIC", "-shared", f"-DNCE_CHAIN_DEPTH={chain_depth}",
        "-DNCE_LAZY_PARSE=1", str(SOURCE), "-o", str(tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode:
        tmp.unlink(missing_ok=True)
        raise NativeLZHFSearchErrorV14(
            "LZHF profile compilation failed:\n" + proc.stdout + proc.stderr
        )
    os.replace(tmp, library)
    stamp_tmp = stamp.with_name(
        f"{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    stamp_tmp.write_text(signature, encoding="utf-8")
    os.replace(stamp_tmp, stamp)
    return library


class NativeLZHFSearchCodecV14:
    """NHL1-compatible LZHF encoder with a selected match-chain search depth."""

    def __init__(self, chain_depth: int = 128, force_build: bool = False):
        self.chain_depth = chain_depth
        path = build_lzhf_search_v14(chain_depth, force_build)
        self.lib = ctypes.CDLL(str(path))
        p8 = ctypes.POINTER(ctypes.c_uint8)
        pp8 = ctypes.POINTER(p8)
        psz = ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_lzhf_compress_v13.argtypes = [
            p8, ctypes.c_size_t, pp8, psz
        ]
        self.lib.nce_lzhf_compress_v13.restype = ctypes.c_int
        self.lib.nce_lzhf_decompress_v13.argtypes = [
            p8, ctypes.c_size_t, ctypes.c_size_t, pp8, psz
        ]
        self.lib.nce_lzhf_decompress_v13.restype = ctypes.c_int
        self.lib.nce_lzhf_free_v13.argtypes = [ctypes.c_void_p]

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
        rc = self.lib.nce_lzhf_compress_v13(
            src, len(raw), ctypes.byref(out), ctypes.byref(size)
        )
        if rc:
            raise NativeLZHFSearchErrorV14(f"native encoder returned {rc}")
        try:
            return ctypes.string_at(out, size.value)
        finally:
            self.lib.nce_lzhf_free_v13(out)

    def decompress(self, encoded: bytes, expected_size: int) -> bytes:
        if expected_size < 0:
            raise ValueError("expected_size must be non-negative")
        encoded = bytes(encoded)
        src = self._buffer(encoded)
        out = ctypes.POINTER(ctypes.c_uint8)()
        size = ctypes.c_size_t(0)
        rc = self.lib.nce_lzhf_decompress_v13(
            src, len(encoded), expected_size, ctypes.byref(out), ctypes.byref(size)
        )
        if rc:
            raise NativeLZHFSearchErrorV14(f"native decoder returned {rc}")
        try:
            restored = ctypes.string_at(out, size.value)
        finally:
            self.lib.nce_lzhf_free_v13(out)
        if len(restored) != expected_size:
            raise NativeLZHFSearchErrorV14("native decoder returned wrong output size")
        return restored


__all__ = [
    "DEPTHS", "NativeLZHFSearchErrorV14", "NativeLZHFSearchCodecV14",
    "build_lzhf_search_v14",
]

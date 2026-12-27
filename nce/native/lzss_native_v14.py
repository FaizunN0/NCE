#!/usr/bin/env python3
"""Native C LZSS encoder, byte-compatible with the v1.3 Python codec."""
from __future__ import annotations
import ctypes
import os
import platform
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "native" / "c" / "nce_lzss_v14.c"
HEADER = ROOT / "native" / "c" / "nce_lzss_v14.h"
LIBRARY = ROOT / "native" / "c" / "libnce_lzss_v14.so"

class NativeLZSSErrorV14(RuntimeError):
    pass

def build_native_lzss_v14(force: bool = False) -> Path:
    if not SOURCE.is_file() or not HEADER.is_file():
        raise FileNotFoundError("NCE v1.4 LZSS source/header missing")
    cc = os.environ.get("CC", "gcc")
    signature = "|".join((platform.platform(), platform.machine(), cc,
                          str(SOURCE.stat().st_mtime_ns), str(HEADER.stat().st_mtime_ns), "O3"))
    stamp = LIBRARY.with_suffix(".build.txt")
    if LIBRARY.is_file() and stamp.is_file() and not force:
        try:
            if stamp.read_text(encoding="utf-8") == signature:
                return LIBRARY
        except OSError:
            pass
    tmp = LIBRARY.with_name(f"{LIBRARY.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{LIBRARY.suffix}")
    cmd = [cc, "-O3", "-std=c11", "-Wall", "-Wextra", "-Wpedantic",
           "-fPIC", "-shared", str(SOURCE), "-o", str(tmp)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode:
        tmp.unlink(missing_ok=True)
        raise NativeLZSSErrorV14("C compilation failed:\n" + proc.stdout + proc.stderr)
    os.replace(tmp, LIBRARY)
    stamp_tmp = stamp.with_name(f"{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    stamp_tmp.write_text(signature, encoding="utf-8")
    os.replace(stamp_tmp, stamp)
    return LIBRARY

class NativeLZSSCodecV14:
    def __init__(self, force_build: bool = False):
        self.lib = ctypes.CDLL(str(build_native_lzss_v14(force_build)))
        p8 = ctypes.POINTER(ctypes.c_uint8)
        pp8 = ctypes.POINTER(p8)
        psz = ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_lzss_compress_v14.argtypes = [p8, ctypes.c_size_t, pp8, psz]
        self.lib.nce_lzss_compress_v14.restype = ctypes.c_int
        self.lib.nce_lzss_decompress_v14.argtypes = [p8, ctypes.c_size_t, ctypes.c_size_t, pp8, psz]
        self.lib.nce_lzss_decompress_v14.restype = ctypes.c_int
        self.lib.nce_lzss_free_v14.argtypes = [ctypes.c_void_p]

    @staticmethod
    def _buffer(data: bytes):
        return (ctypes.c_uint8 * len(data)).from_buffer_copy(data) if data else (ctypes.c_uint8 * 1)()

    def decompress(self, encoded: bytes, expected_size: int) -> bytes:
        if expected_size < 0:
            raise ValueError("expected_size must be non-negative")
        encoded = bytes(encoded)
        src = self._buffer(encoded)
        out = ctypes.POINTER(ctypes.c_uint8)()
        size = ctypes.c_size_t(0)
        rc = self.lib.nce_lzss_decompress_v14(src, len(encoded), expected_size,
                                             ctypes.byref(out), ctypes.byref(size))
        if rc:
            raise NativeLZSSErrorV14(f"native LZSS decoder returned {rc}")
        try:
            result = ctypes.string_at(out, size.value)
        finally:
            self.lib.nce_lzss_free_v14(out)
        if len(result) != expected_size:
            raise NativeLZSSErrorV14("native LZSS decoder returned wrong output size")
        return result

    def compress(self, raw: bytes) -> bytes:
        raw = bytes(raw)
        src = self._buffer(raw)
        out = ctypes.POINTER(ctypes.c_uint8)()
        size = ctypes.c_size_t(0)
        rc = self.lib.nce_lzss_compress_v14(src, len(raw), ctypes.byref(out), ctypes.byref(size))
        if rc:
            raise NativeLZSSErrorV14(f"native LZSS encoder returned {rc}")
        try:
            return ctypes.string_at(out, size.value)
        finally:
            self.lib.nce_lzss_free_v14(out)

__all__ = ["NativeLZSSCodecV14", "NativeLZSSErrorV14", "build_native_lzss_v14"]

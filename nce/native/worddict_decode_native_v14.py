#!/usr/bin/env python3
"""Native C decoder for the canonical NWD1 intermediate in NCB1 (v1.4)."""
from __future__ import annotations
import ctypes
import os
import platform
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "native" / "c" / "nce_worddict_decode_v14.c"
HEADER = ROOT / "native" / "c" / "nce_worddict_decode_v14.h"
LIBRARY = ROOT / "native" / "c" / "libnce_worddict_decode_v14.so"


class NativeWordDictDecodeErrorV14(RuntimeError):
    pass


def build_native_worddict_decode_v14(force: bool = False) -> Path:
    if not SOURCE.is_file() or not HEADER.is_file():
        raise FileNotFoundError("NWD1 decoder C source/header missing")
    cc = os.environ.get("CC", "gcc")
    signature = "|".join((platform.platform(), platform.machine(), cc,
                          str(SOURCE.stat().st_mtime_ns),
                          str(HEADER.stat().st_mtime_ns), "O3", "nwd1-decode-v14"))
    stamp = LIBRARY.with_suffix(".build.txt")
    if LIBRARY.is_file() and stamp.is_file() and not force:
        try:
            if stamp.read_text(encoding="utf-8") == signature:
                return LIBRARY
        except OSError:
            pass
    tmp = LIBRARY.with_name(f"{LIBRARY.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{LIBRARY.suffix}")
    proc = subprocess.run(
        [cc, "-O3", "-std=c11", "-Wall", "-Wextra", "-Wpedantic",
         "-fPIC", "-shared", str(SOURCE), "-o", str(tmp)],
        capture_output=True, text=True,
    )
    if proc.returncode:
        tmp.unlink(missing_ok=True)
        raise NativeWordDictDecodeErrorV14("NWD1 decoder C build failed:\n" + proc.stdout + proc.stderr)
    os.replace(tmp, LIBRARY)
    stamp_tmp = stamp.with_name(f"{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    stamp_tmp.write_text(signature, encoding="utf-8")
    os.replace(stamp_tmp, stamp)
    return LIBRARY


class NativeWordDictDecoderV14:
    def __init__(self, force_build: bool = False):
        self.lib = ctypes.CDLL(str(build_native_worddict_decode_v14(force_build)))
        p8 = ctypes.POINTER(ctypes.c_uint8)
        pp8 = ctypes.POINTER(p8)
        psz = ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_worddict_decode_intermediate_v14.argtypes = [
            p8, ctypes.c_size_t, ctypes.c_size_t, pp8, psz
        ]
        self.lib.nce_worddict_decode_intermediate_v14.restype = ctypes.c_int
        self.lib.nce_worddict_decode_free_v14.argtypes = [ctypes.c_void_p]
        self.lib.nce_worddict_decode_free_v14.restype = None

    @staticmethod
    def _buffer(data: bytes):
        return (ctypes.c_uint8 * len(data)).from_buffer_copy(data) if data else (ctypes.c_uint8 * 1)()

    def decode_intermediate(self, intermediate: bytes, expected_size: int) -> bytes:
        if expected_size < 0:
            raise ValueError("expected_size must be non-negative")
        intermediate = bytes(intermediate)
        src = self._buffer(intermediate)
        out = ctypes.POINTER(ctypes.c_uint8)()
        out_n = ctypes.c_size_t(0)
        rc = self.lib.nce_worddict_decode_intermediate_v14(
            src, len(intermediate), expected_size, ctypes.byref(out), ctypes.byref(out_n)
        )
        if rc == -2:
            raise MemoryError("NWD1 decoder allocation failed")
        if rc == -1:
            raise ValueError("invalid NWD1 decoder arguments")
        if rc != 0:
            raise ValueError("invalid or corrupt NWD1 intermediate")
        try:
            result = ctypes.string_at(out, out_n.value)
        finally:
            self.lib.nce_worddict_decode_free_v14(out)
        if len(result) != expected_size:
            raise NativeWordDictDecodeErrorV14("NWD1 decoder returned wrong output size")
        return result


__all__ = ["NativeWordDictDecoderV14", "NativeWordDictDecodeErrorV14",
           "build_native_worddict_decode_v14"]

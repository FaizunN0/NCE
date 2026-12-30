#!/usr/bin/env python3
"""Experimental native C BMTF v14 with one fewer O(n) uint32 workspace array."""
from __future__ import annotations
import ctypes, os, platform, subprocess, uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
NATIVE_DIR=ROOT/"native"/"c"/"experiments"
SOURCE=NATIVE_DIR/"nce_bmtf_memory_v14.c"
HEADER=NATIVE_DIR/"nce_bmtf_memory_v14.h"
LIBRARY=NATIVE_DIR/"libnce_bmtf_memory_v14.so"

class NativeBMTFMemoryErrorV14(RuntimeError):
    """Experimental native BMTF v14 build or runtime failure."""

def build_native_bmtf_memory_v14(force_build: bool=False)->Path:
    if not SOURCE.is_file() or not HEADER.is_file():
        raise FileNotFoundError("NCE experimental BMTF v14 source/header missing")
    NATIVE_DIR.mkdir(parents=True,exist_ok=True)
    cc=os.environ.get("CC","gcc")
    signature="|".join((platform.platform(),platform.machine(),cc,
        str(SOURCE.stat().st_mtime_ns),str(HEADER.stat().st_mtime_ns),
        "rank-scratch-reuse=1","O3"))
    stamp=LIBRARY.with_suffix(".build.txt")
    if LIBRARY.is_file() and stamp.is_file() and not force_build:
        try:
            if stamp.read_text(encoding="utf-8")==signature:return LIBRARY
        except OSError:pass
    tmp=LIBRARY.with_name(f"{LIBRARY.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{LIBRARY.suffix}")
    cmd=[cc,"-O3","-std=c11","-Wall","-Wextra","-Wpedantic","-fPIC","-shared",str(SOURCE),"-o",str(tmp)]
    proc=subprocess.run(cmd,capture_output=True,text=True)
    if proc.returncode:
        tmp.unlink(missing_ok=True)
        raise NativeBMTFMemoryErrorV14("BMTF memory profile compilation failed:\n"+proc.stdout+proc.stderr)
    os.replace(tmp,LIBRARY)
    stamp_tmp=stamp.with_name(f"{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    stamp_tmp.write_text(signature,encoding="utf-8")
    os.replace(stamp_tmp,stamp)
    return LIBRARY

class NativeBMTFMemoryV14:
    """Same transform API and NBM1 payload as native BMTF v13."""
    def __init__(self,force_build:bool=False):
        self.lib=ctypes.CDLL(str(build_native_bmtf_memory_v14(force_build)))
        p8=ctypes.POINTER(ctypes.c_uint8);pp8=ctypes.POINTER(p8);psz=ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_bmtf_transform_v14.argtypes=[p8,ctypes.c_size_t,pp8,psz,pp8,psz]
        self.lib.nce_bmtf_transform_v14.restype=ctypes.c_int
        self.lib.nce_bmtf_inverse_v14.argtypes=[p8,ctypes.c_size_t,ctypes.c_size_t,ctypes.c_uint32,pp8,psz]
        self.lib.nce_bmtf_inverse_v14.restype=ctypes.c_int
        self.lib.nce_bmtf_free_v14.argtypes=[ctypes.c_void_p]
    @staticmethod
    def _buffer(data:bytes|bytearray):
        if isinstance(data,bytearray):
            return (ctypes.c_uint8*len(data)).from_buffer(data) if data else (ctypes.c_uint8*1)()
        return (ctypes.c_uint8*len(data)).from_buffer_copy(data) if data else (ctypes.c_uint8*1)()
    def transform(self,raw:bytes|bytearray):
        if not isinstance(raw,(bytes,bytearray)):raw=bytes(raw)
        src=self._buffer(raw);prefix=ctypes.POINTER(ctypes.c_uint8)();pn=ctypes.c_size_t(0)
        transformed=ctypes.POINTER(ctypes.c_uint8)();tn=ctypes.c_size_t(0)
        rc=self.lib.nce_bmtf_transform_v14(src,len(raw),ctypes.byref(prefix),ctypes.byref(pn),ctypes.byref(transformed),ctypes.byref(tn))
        if rc==1:return None
        if rc:raise NativeBMTFMemoryErrorV14(f"BMTF transform returned {rc}")
        try:return ctypes.string_at(prefix,pn.value),ctypes.string_at(transformed,tn.value)
        finally:
            self.lib.nce_bmtf_free_v14(prefix);self.lib.nce_bmtf_free_v14(transformed)
    def inverse(self,transformed:bytes,raw_size:int,primary:int)->bytes:
        transformed=bytes(transformed);src=self._buffer(transformed)
        output=ctypes.POINTER(ctypes.c_uint8)();on=ctypes.c_size_t(0)
        rc=self.lib.nce_bmtf_inverse_v14(src,len(transformed),raw_size,primary,ctypes.byref(output),ctypes.byref(on))
        if rc:raise NativeBMTFMemoryErrorV14(f"BMTF inverse returned {rc}")
        try:result=ctypes.string_at(output,on.value)
        finally:self.lib.nce_bmtf_free_v14(output)
        if len(result)!=raw_size:raise NativeBMTFMemoryErrorV14("BMTF inverse returned wrong output size")
        return result

__all__=["NativeBMTFMemoryErrorV14","NativeBMTFMemoryV14","build_native_bmtf_memory_v14"]

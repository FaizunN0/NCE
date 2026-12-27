#!/usr/bin/env python3
"""Native C LZHF balanced profile for NCE v1.3. Standard-library only."""
from __future__ import annotations
import ctypes, os, platform, subprocess, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'native'/'c'/'nce_lzhf_v13.c'
HEADER=ROOT/'native'/'c'/'nce_lzhf_v13.h'
LIBRARY=ROOT/'native'/'c'/'libnce_lzhf_v13.so'
class NativeLZHFErrorV13(RuntimeError): pass

def build_native_lzhf_v13(force:bool=False)->Path:
    if not SOURCE.is_file() or not HEADER.is_file(): raise FileNotFoundError('NCE v1.3 LZHF source/header missing')
    cc=os.environ.get('CC','gcc')
    signature='|'.join((platform.platform(),platform.machine(),cc,str(SOURCE.stat().st_mtime_ns),str(HEADER.stat().st_mtime_ns),'depth=128','lazy=1','O3'))
    stamp=LIBRARY.with_suffix('.build.txt')
    if LIBRARY.is_file() and stamp.is_file() and not force:
        try:
            if stamp.read_text(encoding='utf-8')==signature:return LIBRARY
        except OSError: pass
    tmp=LIBRARY.with_name(f'{LIBRARY.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{LIBRARY.suffix}')
    cmd=[cc,'-O3','-std=c11','-Wall','-Wextra','-Wpedantic','-fPIC','-shared','-DNCE_CHAIN_DEPTH=128','-DNCE_LAZY_PARSE=1',str(SOURCE),'-o',str(tmp)]
    proc=subprocess.run(cmd,capture_output=True,text=True)
    if proc.returncode:
        tmp.unlink(missing_ok=True);raise NativeLZHFErrorV13('C compilation failed:\n'+proc.stdout+proc.stderr)
    os.replace(tmp,LIBRARY)
    stamp_tmp=stamp.with_name(f'{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp')
    stamp_tmp.write_text(signature,encoding='utf-8');os.replace(stamp_tmp,stamp);return LIBRARY

class NativeLZHFCodecV13:
    def __init__(self,force_build:bool=False):
        path=build_native_lzhf_v13(force_build);self.lib=ctypes.CDLL(str(path));p8=ctypes.POINTER(ctypes.c_uint8);pp8=ctypes.POINTER(p8);psz=ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_lzhf_compress_v13.argtypes=[p8,ctypes.c_size_t,pp8,psz];self.lib.nce_lzhf_compress_v13.restype=ctypes.c_int
        self.lib.nce_lzhf_decompress_v13.argtypes=[p8,ctypes.c_size_t,ctypes.c_size_t,pp8,psz];self.lib.nce_lzhf_decompress_v13.restype=ctypes.c_int
        self.lib.nce_lzhf_free_v13.argtypes=[ctypes.c_void_p]
    @staticmethod
    def _buffer(data:bytes):return (ctypes.c_uint8*len(data)).from_buffer_copy(data) if data else (ctypes.c_uint8*1)()
    def compress(self,raw:bytes)->bytes:
        raw=bytes(raw);src=self._buffer(raw);out=ctypes.POINTER(ctypes.c_uint8)();n=ctypes.c_size_t(0)
        rc=self.lib.nce_lzhf_compress_v13(src,len(raw),ctypes.byref(out),ctypes.byref(n))
        if rc:raise NativeLZHFErrorV13(f'native encoder returned {rc}')
        try:return ctypes.string_at(out,n.value)
        finally:self.lib.nce_lzhf_free_v13(out)
    def decompress(self,encoded:bytes,expected_size:int)->bytes:
        if expected_size<0:raise ValueError('expected_size must be non-negative')
        encoded=bytes(encoded);src=self._buffer(encoded);out=ctypes.POINTER(ctypes.c_uint8)();n=ctypes.c_size_t(0)
        rc=self.lib.nce_lzhf_decompress_v13(src,len(encoded),expected_size,ctypes.byref(out),ctypes.byref(n))
        if rc:raise NativeLZHFErrorV13(f'native decoder returned {rc}')
        try:result=ctypes.string_at(out,n.value)
        finally:self.lib.nce_lzhf_free_v13(out)
        if len(result)!=expected_size:raise NativeLZHFErrorV13('native decoder returned wrong output size')
        return result
__all__=['NativeLZHFCodecV13','NativeLZHFErrorV13','build_native_lzhf_v13']

#!/usr/bin/env python3
"""Native C Burrows-Wheeler + Move-to-Front transform for NCE v1.3."""
from __future__ import annotations
import ctypes, os, platform, subprocess, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'native'/'c'/'nce_bmtf_v13.c';HEADER=ROOT/'native'/'c'/'nce_bmtf_v13.h';LIBRARY=ROOT/'native'/'c'/'libnce_bmtf_v13.so'
class NativeBMTFErrorV13(RuntimeError):pass

def build_native_bmtf_v13(force:bool=False)->Path:
    if not SOURCE.is_file() or not HEADER.is_file():raise FileNotFoundError('NBM1 C source/header missing')
    cc=os.environ.get('CC','gcc');sig='|'.join((platform.platform(),platform.machine(),cc,str(SOURCE.stat().st_mtime_ns),str(HEADER.stat().st_mtime_ns),'O3'))
    stamp=LIBRARY.with_suffix('.build.txt')
    if LIBRARY.is_file() and stamp.is_file() and not force:
        try:
            if stamp.read_text(encoding='utf-8')==sig:return LIBRARY
        except OSError:pass
    tmp=LIBRARY.with_name(f'{LIBRARY.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{LIBRARY.suffix}');p=subprocess.run([cc,'-O3','-std=c11','-Wall','-Wextra','-Wpedantic','-fPIC','-shared',str(SOURCE),'-o',str(tmp)],capture_output=True,text=True)
    if p.returncode:tmp.unlink(missing_ok=True);raise NativeBMTFErrorV13('NBM1 C build failed:\n'+p.stdout+p.stderr)
    os.replace(tmp,LIBRARY)
    stamp_tmp=stamp.with_name(f'{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp')
    stamp_tmp.write_text(sig,encoding='utf-8');os.replace(stamp_tmp,stamp);return LIBRARY
class NativeBMTFV13:
    def __init__(self,force_build:bool=False):
        self.lib=ctypes.CDLL(str(build_native_bmtf_v13(force_build)));p8=ctypes.POINTER(ctypes.c_uint8);pp8=ctypes.POINTER(p8);psz=ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_bmtf_transform_v13.argtypes=[p8,ctypes.c_size_t,pp8,psz,pp8,psz];self.lib.nce_bmtf_transform_v13.restype=ctypes.c_int
        self.lib.nce_bmtf_inverse_v13.argtypes=[p8,ctypes.c_size_t,ctypes.c_size_t,ctypes.c_uint32,pp8,psz];self.lib.nce_bmtf_inverse_v13.restype=ctypes.c_int
        self.lib.nce_bmtf_free_v13.argtypes=[ctypes.c_void_p]
    @staticmethod
    def _buffer(data: bytes | bytearray):
        # Writable bytearrays can be exposed directly to C for the duration of
        # the call. Immutable bytes keep the safe copy-based path.
        if isinstance(data, bytearray):
            return (ctypes.c_uint8 * len(data)).from_buffer(data) if data else (ctypes.c_uint8 * 1)()
        return (ctypes.c_uint8 * len(data)).from_buffer_copy(data) if data else (ctypes.c_uint8 * 1)()
    def inverse(self,transformed:bytes,raw_size:int,primary:int)->bytes:
        src=self._buffer(transformed);out=ctypes.POINTER(ctypes.c_uint8)();n=ctypes.c_size_t(0)
        rc=self.lib.nce_bmtf_inverse_v13(src,len(transformed),raw_size,primary,ctypes.byref(out),ctypes.byref(n))
        if rc:raise NativeBMTFErrorV13(f'NBM1 inverse returned {rc}')
        try:return ctypes.string_at(out,n.value)
        finally:self.lib.nce_bmtf_free_v13(out)
    def transform(self,raw:bytes|bytearray):
        if not isinstance(raw,(bytes,bytearray)):raw=bytes(raw)
        src=self._buffer(raw);pre=ctypes.POINTER(ctypes.c_uint8)();pn=ctypes.c_size_t();out=ctypes.POINTER(ctypes.c_uint8)();on=ctypes.c_size_t()
        rc=self.lib.nce_bmtf_transform_v13(src,len(raw),ctypes.byref(pre),ctypes.byref(pn),ctypes.byref(out),ctypes.byref(on))
        if rc==1:return None
        if rc:raise NativeBMTFErrorV13(f'NBM1 transform returned {rc}')
        try:return ctypes.string_at(pre,pn.value),ctypes.string_at(out,on.value)
        finally:self.lib.nce_bmtf_free_v13(pre);self.lib.nce_bmtf_free_v13(out)
__all__=['NativeBMTFV13','NativeBMTFErrorV13','build_native_bmtf_v13']

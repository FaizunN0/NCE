#!/usr/bin/env python3
"""Native C NWD1 dictionary transform for NCE v1.3."""
from __future__ import annotations
import ctypes, os, platform, subprocess, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'native'/'c'/'nce_worddict_v13.c';HEADER=ROOT/'native'/'c'/'nce_worddict_v13.h';LIBRARY=ROOT/'native'/'c'/'libnce_worddict_v13.so'
class NativeWordDictErrorV13(RuntimeError):pass

def build_native_worddict_v13(force:bool=False)->Path:
    if not SOURCE.is_file() or not HEADER.is_file():raise FileNotFoundError('NWD1 source/header missing')
    cc=os.environ.get('CC','gcc');sig='|'.join((platform.platform(),platform.machine(),cc,str(SOURCE.stat().st_mtime_ns),str(HEADER.stat().st_mtime_ns),'O3'))
    stamp=LIBRARY.with_suffix('.build.txt')
    if LIBRARY.is_file() and stamp.is_file() and not force:
        try:
            if stamp.read_text(encoding='utf-8')==sig:return LIBRARY
        except OSError:pass
    tmp=LIBRARY.with_name(f'{LIBRARY.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{LIBRARY.suffix}')
    p=subprocess.run([cc,'-O3','-std=c11','-Wall','-Wextra','-Wpedantic','-fPIC','-shared',str(SOURCE),'-o',str(tmp)],capture_output=True,text=True)
    if p.returncode:tmp.unlink(missing_ok=True);raise NativeWordDictErrorV13('NWD1 C build failed:\n'+p.stdout+p.stderr)
    os.replace(tmp,LIBRARY)
    stamp_tmp=stamp.with_name(f'{stamp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp')
    stamp_tmp.write_text(sig,encoding='utf-8');os.replace(stamp_tmp,stamp);return LIBRARY

class NativeWordDictV13:
    def __init__(self,force_build:bool=False):
        self.lib=ctypes.CDLL(str(build_native_worddict_v13(force_build)))
        p8=ctypes.POINTER(ctypes.c_uint8);pp8=ctypes.POINTER(p8);psz=ctypes.POINTER(ctypes.c_size_t)
        self.lib.nce_worddict_prepare_v13.argtypes=[p8,ctypes.c_size_t,pp8,psz,pp8,psz]
        self.lib.nce_worddict_prepare_v13.restype=ctypes.c_int
        self.lib.nce_worddict_free_v13.argtypes=[ctypes.c_void_p]
    @staticmethod
    def _buffer(data:bytes):return (ctypes.c_uint8*len(data)).from_buffer_copy(data) if data else (ctypes.c_uint8*1)()
    def prepare(self,raw:bytes):
        raw=bytes(raw);src=self._buffer(raw);prefix=ctypes.POINTER(ctypes.c_uint8)();prefix_n=ctypes.c_size_t(0);trans=ctypes.POINTER(ctypes.c_uint8)();trans_n=ctypes.c_size_t(0)
        rc=self.lib.nce_worddict_prepare_v13(src,len(raw),ctypes.byref(prefix),ctypes.byref(prefix_n),ctypes.byref(trans),ctypes.byref(trans_n))
        if rc==1:return None
        if rc:raise NativeWordDictErrorV13(f'NWD1 transform returned {rc}')
        try:return ctypes.string_at(prefix,prefix_n.value),ctypes.string_at(trans,trans_n.value)
        finally:
            self.lib.nce_worddict_free_v13(prefix);self.lib.nce_worddict_free_v13(trans)
__all__=['NativeWordDictV13','NativeWordDictErrorV13','build_native_worddict_v13']

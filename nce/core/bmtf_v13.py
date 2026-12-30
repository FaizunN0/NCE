#!/usr/bin/env python3
"""NBM1 block-sorting transform + NCE NHL1 payload."""
from __future__ import annotations
import struct
from nce.native.bmtf_memory_v14 import NativeBMTFMemoryV14
from nce_bmtf_native_v13 import NativeBMTFV13

def encode_candidate(raw:bytes,codec,direct_payload:bytes):
    transformed=NativeBMTFMemoryV14().transform(raw)
    if transformed is None:return None
    prefix,mtf_rle=transformed
    packed=codec.compress(mtf_rle)
    result=prefix+struct.pack('<I',len(packed))+packed
    return result if len(result)<len(direct_payload) else None

def _read_varint(data:bytes,pos:int):
    value=0;shift=0
    while True:
        if pos>=len(data) or shift>28:raise ValueError('invalid NBM1 zero-run varint')
        b=data[pos];pos+=1;value|=(b&127)<<shift
        if not (b&128):break
        shift+=7
    if value<2:raise ValueError('NBM1 zero-run must be at least two')
    return value,pos

def decode(encoded:bytes,expected_size:int,codec)->bytes:
    if len(encoded)<20 or encoded[:4]!=b'NBM1':raise ValueError('invalid NBM1 header')
    raw_n,primary,trans_n=struct.unpack_from('<III',encoded,4)
    packed_n=struct.unpack_from('<I',encoded,16)[0]
    if raw_n!=expected_size or trans_n>expected_size*2 or primary>=max(1,raw_n):raise ValueError('invalid NBM1 sizes/primary')
    if 20+packed_n!=len(encoded):raise ValueError('NBM1 compressed size mismatch')
    mtf_rle=codec.decompress(encoded[20:],trans_n)
    from nce_bmtf_native_v13 import NativeBMTFV13
    return NativeBMTFV13().inverse(mtf_rle,raw_n,primary)

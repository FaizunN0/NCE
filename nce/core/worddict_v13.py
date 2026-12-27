#!/usr/bin/env python3
"""Experimental reversible per-chunk UTF-8 word dictionary transform (NWD1)."""
from __future__ import annotations
import struct
from nce_lzhf_native_v13 import NativeLZHFCodecV13
MAGIC=b'NWD1'

def encode_prepared(prepared, codec, direct_payload:bytes|None=None):
    """Encode an already prepared (prefix, transformed) NWD1 pair."""
    if prepared is None:return None
    prefix,transformed=prepared
    packed=codec.compress(transformed)
    result=prefix+struct.pack('<II',len(transformed),len(packed))+packed
    return result if direct_payload is None or len(result)<len(direct_payload) else None

def encode_candidate(raw:bytes, codec, direct_payload:bytes, max_entries:int=255):
    """Build NWD1 using native C tokenizer and LZHF; return only if smaller than direct LZHF."""
    from nce_worddict_native_v13 import NativeWordDictV13
    prepared=NativeWordDictV13().prepare(raw)
    return encode_prepared(prepared,codec,direct_payload)

def decode(encoded:bytes, expected_size:int, codec=None)->bytes:
    codec=codec or NativeLZHFCodecV13()
    if len(encoded)<10 or encoded[:4]!=MAGIC:raise ValueError('invalid NWD1 header')
    count=struct.unpack_from('<H',encoded,4)[0]
    if count>255:raise ValueError('invalid dictionary size')
    pos=6;words=[]
    for _ in range(count):
        if pos+2>len(encoded):raise ValueError('truncated dictionary length')
        n=struct.unpack_from('<H',encoded,pos)[0];pos+=2
        if n<4 or pos+n>len(encoded):raise ValueError('invalid dictionary entry')
        words.append(encoded[pos:pos+n]);pos+=n
    if pos+8>len(encoded):raise ValueError('missing compressed lengths')
    transformed_n,packed_n=struct.unpack_from('<II',encoded,pos);pos+=8
    if pos+packed_n!=len(encoded):raise ValueError('compressed payload size mismatch')
    if transformed_n>expected_size:raise ValueError('transformed size exceeds original size')
    transformed=codec.decompress(encoded[pos:],transformed_n)
    out=bytearray();i=0
    while i<len(transformed):
        b=transformed[i];i+=1
        if b==255:
            if i>=len(transformed):raise ValueError('truncated dictionary reference')
            idx=transformed[i];i+=1
            if idx>=len(words):raise ValueError('invalid dictionary reference')
            out.extend(words[idx])
        else:out.append(b)
        if len(out)>expected_size:raise ValueError('decoded data exceeds expected size')
    if len(out)!=expected_size:raise ValueError('decoded size mismatch')
    return bytes(out)


def encode(raw:bytes, codec=None, max_entries:int=255):
    codec=codec or NativeLZHFCodecV13()
    direct=codec.compress(raw)
    return encode_candidate(raw,codec,direct,max_entries=max_entries)

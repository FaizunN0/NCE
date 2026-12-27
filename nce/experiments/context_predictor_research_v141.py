#!/usr/bin/env python3
"""Experimental reversible order-1/order-2 XOR predictors; NOT a production codec.

Python standard library only. The output is a reversible transform stream, not a
self-describing archive payload. Parameters must be known by the decoder.
"""
from __future__ import annotations
from array import array


def _validate(min_seen: int, confidence_pct: int) -> None:
    if min_seen < 1:
        raise ValueError("min_seen must be at least 1")
    if not 1 <= confidence_pct <= 100:
        raise ValueError("confidence_pct must be in [1, 100]")


def order1_encode(data: bytes, min_seen: int = 2, confidence_pct: int = 85) -> bytes:
    _validate(min_seen, confidence_pct)
    counts = array("I", [0]) * (257 * 256)
    totals = [0] * 257
    best = [0] * 257
    best_count = [0] * 257
    out = bytearray(len(data))
    prev = 256
    for i, value in enumerate(data):
        total = totals[prev]
        predicted = best[prev]
        if total >= min_seen and best_count[prev] * 100 >= total * confidence_pct:
            out[i] = value ^ predicted
        else:
            out[i] = value
        index = prev * 256 + value
        counts[index] += 1
        current_count = counts[index]
        totals[prev] = total + 1
        if current_count > best_count[prev]:
            best_count[prev] = current_count
            best[prev] = value
        prev = value
    return bytes(out)


def order1_decode(transformed: bytes, min_seen: int = 2, confidence_pct: int = 85) -> bytes:
    _validate(min_seen, confidence_pct)
    counts = array("I", [0]) * (257 * 256)
    totals = [0] * 257
    best = [0] * 257
    best_count = [0] * 257
    out = bytearray(len(transformed))
    prev = 256
    for i, encoded in enumerate(transformed):
        total = totals[prev]
        predicted = best[prev]
        value = (encoded ^ predicted) if total >= min_seen and best_count[prev] * 100 >= total * confidence_pct else encoded
        out[i] = value
        index = prev * 256 + value
        counts[index] += 1
        current_count = counts[index]
        totals[prev] = total + 1
        if current_count > best_count[prev]:
            best_count[prev] = current_count
            best[prev] = value
        prev = value
    return bytes(out)


def order2_encode(data: bytes, min_seen: int = 4, confidence_pct: int = 80) -> bytes:
    _validate(min_seen, confidence_pct)
    counts: dict[int, int] = {}
    totals: dict[int, int] = {}
    best: dict[int, int] = {}
    best_count: dict[int, int] = {}
    out = bytearray(len(data))
    prev1 = prev2 = 256
    for i, value in enumerate(data):
        context = (prev1 << 9) | prev2
        total = totals.get(context, 0)
        count = best_count.get(context, 0)
        predicted = best.get(context, 0)
        out[i] = (value ^ predicted) if total >= min_seen and count * 100 >= total * confidence_pct else value
        key = (context << 8) | value
        current_count = counts.get(key, 0) + 1
        counts[key] = current_count
        totals[context] = total + 1
        if current_count > count:
            best_count[context] = current_count
            best[context] = value
        prev1, prev2 = prev2, value
    return bytes(out)


def order2_decode(transformed: bytes, min_seen: int = 4, confidence_pct: int = 80) -> bytes:
    _validate(min_seen, confidence_pct)
    counts: dict[int, int] = {}
    totals: dict[int, int] = {}
    best: dict[int, int] = {}
    best_count: dict[int, int] = {}
    out = bytearray(len(transformed))
    prev1 = prev2 = 256
    for i, encoded in enumerate(transformed):
        context = (prev1 << 9) | prev2
        total = totals.get(context, 0)
        count = best_count.get(context, 0)
        predicted = best.get(context, 0)
        value = (encoded ^ predicted) if total >= min_seen and count * 100 >= total * confidence_pct else encoded
        out[i] = value
        key = (context << 8) | value
        current_count = counts.get(key, 0) + 1
        counts[key] = current_count
        totals[context] = total + 1
        if current_count > count:
            best_count[context] = current_count
            best[context] = value
        prev1, prev2 = prev2, value
    return bytes(out)

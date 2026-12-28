"""Mathematical byte statistics and lossless candidate cost selection.

This module is diagnostic/experimental. It does not transform or discard data.
Entropy values are empirical model estimates, not a promise that arbitrary
input can be compressed to that many bytes.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from array import array
from typing import Iterable

MAX_ANALYSIS_BYTES = 16 * 1024 * 1024


def _varint_size(value: int) -> int:
    size = 1
    while value >= 0x80:
        value >>= 7
        size += 1
    return size


class MathModelError(ValueError):
    """Invalid input, metric, or compression-candidate record."""


@dataclass(frozen=True)
class CandidateCost:
    """Measured cost for one candidate that has passed exact round-trip tests."""

    name: str
    payload_bytes: int
    encode_ns: int
    decode_ns: int
    peak_memory_bytes: int
    exact_roundtrip: bool
    complexity_rank: int = 0

    def __post_init__(self) -> None:
        if not self.name:
            raise MathModelError("candidate name must not be empty")
        for field_name in ("payload_bytes", "encode_ns", "decode_ns", "peak_memory_bytes", "complexity_rank"):
            value = getattr(self, field_name)
            if value < 0:
                raise MathModelError(f"{field_name} must be non-negative")


def analyze_bytes(data: bytes | bytearray | memoryview) -> dict:
    """Return empirical zero/first-order entropy and exact byte-pattern metrics.

    H0 is the empirical zero-order entropy in bits/byte. H1 is the empirical
    first-order conditional entropy for adjacent byte pairs. The corresponding
    bit counts omit model headers, finite-sample coding overhead and framing.
    They are diagnostics, never used as an output-size promise.
    """
    view = memoryview(data).cast("B")
    size = len(view)
    if size > MAX_ANALYSIS_BYTES:
        raise MathModelError("analysis input exceeds the configured bound")

    frequencies = [0] * 256
    pair_counts = array("I", [0]) * (256 * 256)
    row_totals = [0] * 256
    unique_pairs = 0
    run_count = 0
    max_run = 0
    current_run = 0
    previous = -1

    for value in view:
        frequencies[value] += 1
        if value == previous:
            current_run += 1
        else:
            if current_run:
                run_count += 1
                if current_run > max_run:
                    max_run = current_run
            current_run = 1

        if previous >= 0:
            pair_index = (previous << 8) | value
            if pair_counts[pair_index] == 0:
                unique_pairs += 1
            pair_counts[pair_index] += 1
            row_totals[previous] += 1
        previous = value

    if current_run:
        run_count += 1
        if current_run > max_run:
            max_run = current_run

    if size:
        h0 = -sum((count / size) * math.log2(count / size)
                  for count in frequencies if count)
    else:
        h0 = 0.0

    pair_total = max(0, size - 1)
    h1 = 0.0
    if pair_total:
        for previous_value, row_count in enumerate(row_totals):
            if not row_count:
                continue
            conditional_entropy = 0.0
            base = previous_value << 8
            for next_value in range(256):
                count = pair_counts[base | next_value]
                if count:
                    probability = count / row_count
                    conditional_entropy -= probability * math.log2(probability)
            h1 += (row_count / pair_total) * conditional_entropy

    h0_bits = size * h0
    h1_bits = (h0 + (size - 1) * h1) if size else 0.0

    # Transparent, deliberately simple estimates for storing the empirical
    # probability tables themselves. These are not a coded stream format.
    h0_table_bytes = 0
    h1_table_bytes = 0
    if size:
        h0_table_bytes = 8 + sum(
            1 + _varint_size(count) for count in frequencies if count
        )
        h1_table_bytes = 8
        for previous_value, row_count in enumerate(row_totals):
            if not row_count:
                continue
            base = previous_value << 8
            row_unique = sum(1 for next_value in range(256) if pair_counts[base | next_value])
            h1_table_bytes += 1 + _varint_size(row_unique)
            for next_value in range(256):
                count = pair_counts[base | next_value]
                if count:
                    h1_table_bytes += 1 + _varint_size(count)

    h0_total_bytes = (math.ceil(h0_bits / 8) if h0_bits else 0) + h0_table_bytes
    h1_total_bytes = (math.ceil(h1_bits / 8) if h1_bits else 0) + h1_table_bytes
    repeated_run_bytes = max(0, size - run_count)
    run_redundancy = repeated_run_bytes / size if size else 0.0
    pair_redundancy = (1.0 - unique_pairs / pair_total) if pair_total else 0.0

    if size == 0:
        profile = "empty"
    elif h0 >= 7.75 and run_redundancy < 0.01 and pair_redundancy < 0.25:
        profile = "high-entropy-like"
    elif run_redundancy >= 0.25:
        profile = "run-heavy"
    elif h1 + 0.25 < h0:
        profile = "context-structured"
    elif h0 < 4.0:
        profile = "low-alphabet-or-repetitive"
    else:
        profile = "mixed"

    return {
        "input_bytes": size,
        "symbol_count": sum(1 for count in frequencies if count),
        "unique_adjacent_pairs": unique_pairs,
        "adjacent_pair_count": pair_total,
        "run_count": run_count,
        "longest_run_bytes": max_run,
        "run_redundancy_ratio": round(run_redundancy, 8),
        "adjacent_pair_redundancy_ratio": round(pair_redundancy, 8),
        "entropy_zero_order_bits_per_byte": round(h0, 8),
        "entropy_first_order_bits_per_byte": round(h1, 8),
        "zero_order_model_bits_estimate": round(h0_bits, 3),
        "first_order_model_bits_estimate": round(h1_bits, 3),
        "zero_order_model_bytes_estimate": math.ceil(h0_bits / 8) if h0_bits else 0,
        "first_order_model_bytes_estimate": math.ceil(h1_bits / 8) if h1_bits else 0,
        "zero_order_model_table_bytes_estimate": h0_table_bytes,
        "first_order_model_table_bytes_estimate": h1_table_bytes,
        "zero_order_total_with_naive_table_estimate": h0_total_bytes,
        "first_order_total_with_naive_table_estimate": h1_total_bytes,
        "model_table_note": "Naive explicit frequency-table storage estimate; actual coder headers and metadata will differ.",
        "profile": profile,
        "warning": "Entropy-only estimates omit model storage. Total-with-table values use a simple explicit table estimate; neither guarantees an achievable compressed size.",
    }


def pareto_frontier(candidates: Iterable[CandidateCost]) -> list[CandidateCost]:
    """Return exact candidates not dominated across size, time, and memory.

    A candidate is dominated only when another candidate is no worse in all
    four dimensions (payload, encode, decode, peak memory) and strictly better
    in at least one. Inexact or unverified candidates are always excluded.
    """
    rows = [item for item in candidates if item.exact_roundtrip]
    for item in rows:
        if not isinstance(item, CandidateCost):
            raise MathModelError("all candidates must be CandidateCost instances")
    frontier: list[CandidateCost] = []
    for candidate in rows:
        dominated = False
        a = (candidate.payload_bytes, candidate.encode_ns,
             candidate.decode_ns, candidate.peak_memory_bytes)
        for other in rows:
            if other is candidate:
                continue
            b = (other.payload_bytes, other.encode_ns,
                 other.decode_ns, other.peak_memory_bytes)
            if all(x <= y for x, y in zip(b, a)) and any(x < y for x, y in zip(b, a)):
                dominated = True
                break
        if not dominated:
            frontier.append(candidate)
    return sorted(frontier, key=lambda item: (
        item.payload_bytes, item.encode_ns + item.decode_ns,
        item.peak_memory_bytes, item.complexity_rank, item.name,
    ))


def choose_candidate(
    candidates: Iterable[CandidateCost],
    *,
    max_encode_ns: int | None = None,
    max_decode_ns: int | None = None,
    max_memory_bytes: int | None = None,
) -> CandidateCost:
    """Choose the smallest exact candidate within optional compute budgets.

    The objective is lexicographic: smallest payload first, then lowest combined
    encode/decode time, then lowest memory and complexity. It never trades away
    exact reconstruction for a smaller file.
    """
    constraints = {
        "max_encode_ns": max_encode_ns,
        "max_decode_ns": max_decode_ns,
        "max_memory_bytes": max_memory_bytes,
    }
    for name, value in constraints.items():
        if value is not None and value < 0:
            raise MathModelError(f"{name} must be non-negative")

    rows = list(candidates)
    for item in rows:
        if not isinstance(item, CandidateCost):
            raise MathModelError("all candidates must be CandidateCost instances")
    eligible = [
        item for item in rows
        if item.exact_roundtrip
        and (max_encode_ns is None or item.encode_ns <= max_encode_ns)
        and (max_decode_ns is None or item.decode_ns <= max_decode_ns)
        and (max_memory_bytes is None or item.peak_memory_bytes <= max_memory_bytes)
    ]
    if not eligible:
        raise MathModelError("no exact candidate satisfies the requested compute budgets")
    return min(eligible, key=lambda item: (
        item.payload_bytes, item.encode_ns + item.decode_ns,
        item.peak_memory_bytes, item.complexity_rank, item.name,
    ))


__all__ = [
    "MAX_ANALYSIS_BYTES",
    "MathModelError",
    "CandidateCost",
    "analyze_bytes",
    "pareto_frontier",
    "choose_candidate",
]

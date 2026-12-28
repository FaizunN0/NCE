"""Exact modular finite-difference transforms for byte streams.

The transform works in Z/256Z and is reversible at every supported order.
It is an experimental preconditioner, not a compressor: the output has the
same length as its input and must still be encoded by an NCE codec.
"""
from __future__ import annotations

MAX_RAW_BYTES = 4 * 1024 * 1024
MAX_ORDER = 2


class MathDeltaError(ValueError):
    """Invalid finite-difference order or input."""


def _validate(data: bytes | bytearray | memoryview, order: int) -> bytes:
    if not isinstance(order, int) or isinstance(order, bool) or not 0 <= order <= MAX_ORDER:
        raise MathDeltaError(f"order must be between 0 and {MAX_ORDER}")
    raw = bytes(data)
    if len(raw) > MAX_RAW_BYTES:
        raise MathDeltaError("input exceeds the configured chunk bound")
    return raw


def encode(data: bytes | bytearray | memoryview, *, order: int = 1) -> bytes:
    """Apply modular first/second finite differences without losing bytes.

    order=0 returns the source unchanged.
    order=1 emits d[i] = (x[i] - x[i-1]) mod 256.
    order=2 applies the same difference operation twice.
    """
    out = bytearray(_validate(data, order))
    for _ in range(order):
        previous = out[0] if out else 0
        for index in range(1, len(out)):
            current = out[index]
            out[index] = (current - previous) & 0xFF
            previous = current
    return bytes(out)


def decode(data: bytes | bytearray | memoryview, *, order: int = 1, expected_size: int | None = None) -> bytes:
    """Invert modular finite differences exactly."""
    out = bytearray(_validate(data, order))
    if expected_size is not None and expected_size != len(out):
        raise MathDeltaError("expected size does not match transformed stream length")
    for _ in range(order):
        for index in range(1, len(out)):
            out[index] = (out[index] + out[index - 1]) & 0xFF
    return bytes(out)


def inspect(data: bytes | bytearray | memoryview) -> dict:
    """Describe the transform effects without changing the source."""
    raw = _validate(data, 0)
    variants = []
    for order in (1, 2):
        transformed = encode(raw, order=order)
        nonzero = sum(value != 0 for value in transformed)
        variants.append({
            "order": order,
            "transformed_bytes": len(transformed),
            "zero_byte_count": len(transformed) - nonzero,
            "zero_byte_ratio": (len(transformed) - nonzero) / len(transformed) if transformed else 0.0,
            "roundtrip_exact": decode(transformed, order=order, expected_size=len(raw)) == raw,
        })
    return {
        "input_bytes": len(raw),
        "variants": variants,
        "arithmetic_domain": "integers modulo 256 (Z/256Z)",
        "warning": "A transform is not compression; compare the complete NCE-encoded payload including descriptor overhead.",
    }


__all__ = ["MAX_RAW_BYTES", "MAX_ORDER", "MathDeltaError", "encode", "decode", "inspect"]

"""Bounded wrappers for the existing reversible online context predictors.

Predictors are transforms, not entropy coders. The encoder and decoder update
identical state from reconstructed source bytes, so reconstruction is exact.
Order-2 has a deliberately smaller input cap because its Python dictionaries
can grow with the number of observed contexts and transitions.
"""
from __future__ import annotations

from . import context_predictor_research_v141 as _research

MAX_ORDER1_INPUT_BYTES = 1 * 1024 * 1024
MAX_ORDER2_INPUT_BYTES = 64 * 1024
VERSION = 1
ORDER1_MIN_SEEN = 2
ORDER1_CONFIDENCE_PCT = 85
ORDER2_MIN_SEEN = 4
ORDER2_CONFIDENCE_PCT = 80


class ContextTransformError(ValueError):
    """Invalid input, predictor configuration, or restored output."""


def _validate(data: bytes | bytearray | memoryview, *, order: int) -> bytes:
    raw = bytes(data)
    if order == 1:
        maximum = MAX_ORDER1_INPUT_BYTES
    elif order == 2:
        maximum = MAX_ORDER2_INPUT_BYTES
    else:
        raise ContextTransformError("order must be 1 or 2")
    if len(raw) > maximum:
        raise ContextTransformError(f"order-{order} context input exceeds {maximum} bytes")
    return raw


def _validate_params(order: int, min_seen: int, confidence_pct: int) -> None:
    if order not in (1, 2):
        raise ContextTransformError("order must be 1 or 2")
    if not isinstance(min_seen, int) or isinstance(min_seen, bool) or min_seen < 1:
        raise ContextTransformError("min_seen must be a positive integer")
    if not isinstance(confidence_pct, int) or isinstance(confidence_pct, bool) or not 1 <= confidence_pct <= 100:
        raise ContextTransformError("confidence_pct must be an integer between 1 and 100")


def encode_with_params(
    data: bytes | bytearray | memoryview,
    *,
    order: int = 1,
    min_seen: int | None = None,
    confidence_pct: int | None = None,
) -> bytes | None:
    """Encode a predictor residual using explicit bounded parameters."""
    if min_seen is None:
        min_seen = ORDER1_MIN_SEEN if order == 1 else ORDER2_MIN_SEEN
    if confidence_pct is None:
        confidence_pct = ORDER1_CONFIDENCE_PCT if order == 1 else ORDER2_CONFIDENCE_PCT
    _validate_params(order, min_seen, confidence_pct)
    raw = bytes(data)
    maximum = MAX_ORDER1_INPUT_BYTES if order == 1 else MAX_ORDER2_INPUT_BYTES
    if len(raw) > maximum:
        return None
    if order == 1:
        return _research.order1_encode(raw, min_seen, confidence_pct)
    return _research.order2_encode(raw, min_seen, confidence_pct)


def decode_with_params(
    transformed: bytes | bytearray | memoryview,
    *,
    order: int = 1,
    expected_size: int | None = None,
    min_seen: int | None = None,
    confidence_pct: int | None = None,
) -> bytes:
    """Decode with exactly the parameter set used by encode_with_params."""
    if min_seen is None:
        min_seen = ORDER1_MIN_SEEN if order == 1 else ORDER2_MIN_SEEN
    if confidence_pct is None:
        confidence_pct = ORDER1_CONFIDENCE_PCT if order == 1 else ORDER2_CONFIDENCE_PCT
    _validate_params(order, min_seen, confidence_pct)
    residual = _validate(transformed, order=order)
    if expected_size is not None and expected_size != len(residual):
        raise ContextTransformError("expected size does not match transformed size")
    if order == 1:
        return _research.order1_decode(residual, min_seen, confidence_pct)
    return _research.order2_decode(residual, min_seen, confidence_pct)


def encode(data: bytes | bytearray | memoryview, *, order: int = 1) -> bytes | None:
    """Encode using the stable default parameters for each predictor order."""
    return encode_with_params(data, order=order)


def decode(
    transformed: bytes | bytearray | memoryview,
    *,
    order: int = 1,
    expected_size: int | None = None,
) -> bytes:
    """Decode using the stable default parameters for each predictor order."""
    return decode_with_params(transformed, order=order, expected_size=expected_size)


def inspect(data: bytes | bytearray | memoryview) -> dict:
    """Compare bounded order-1/order-2 residual characteristics."""
    raw = bytes(data)
    rows = []
    for order, cap in ((1, MAX_ORDER1_INPUT_BYTES), (2, MAX_ORDER2_INPUT_BYTES)):
        if len(raw) > cap:
            rows.append({
                "order": order,
                "eligible": False,
                "input_cap_bytes": cap,
                "reason": "input exceeds order-specific memory safety cap",
            })
            continue
        residual = encode(raw, order=order)
        nonzero = sum(value != 0 for value in residual)
        rows.append({
            "order": order,
            "eligible": True,
            "input_cap_bytes": cap,
            "residual_bytes": len(residual),
            "zero_byte_ratio": (len(residual) - nonzero) / len(residual) if residual else 0.0,
            "exact_roundtrip": decode(residual, order=order, expected_size=len(raw)) == raw,
        })
    return {
        "input_bytes": len(raw),
        "predictors": rows,
        "warning": "Residual statistics are not compression ratios; include NCE coding, descriptor, and model/compute cost.",
    }


__all__ = [
    "VERSION", "MAX_ORDER1_INPUT_BYTES", "MAX_ORDER2_INPUT_BYTES",
    "ContextTransformError", "encode", "decode", "encode_with_params", "decode_with_params", "inspect",
]

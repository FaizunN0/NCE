"""Experimental chunk-level NCE + Drawing selector.

This module is deliberately outside the .nce archive writer. It compares the
complete candidate payload cost and never selects Drawing on a tie or loss.
Codec implementations are injected so the selector remains standard-library
only and can be tested with the Python or native NCE backends.
"""
from __future__ import annotations

from dataclasses import dataclass
import zlib
from typing import Callable

MAX_RAW_BYTES = 4 * 1024 * 1024
MAX_DRAWING_OVERHEAD = 64 * 1024

Encoder = Callable[[bytes], bytes]
Decoder = Callable[[bytes, int], bytes]


@dataclass(frozen=True)
class HybridSelection:
    """A selected chunk candidate plus the measured alternatives."""

    strategy: str
    payload: bytes
    original_size: int
    intermediate_size: int
    source_crc32: int
    baseline_payload_bytes: int
    drawing_candidate_bytes: int | None
    selected_payload_bytes: int
    drawing_overhead_bytes: int

    @property
    def saved_bytes(self) -> int:
        return self.baseline_payload_bytes - self.selected_payload_bytes

    @property
    def drawing_selected(self) -> bool:
        return self.strategy == "drawing+nce"


class HybridSelectionError(ValueError):
    """Invalid selection metadata or a failed exact reconstruction."""


def select_chunk(
    raw: bytes,
    nce_encode: Encoder,
    *,
    drawing_encode: Encoder | None = None,
    drawing_overhead_bytes: int = 4,
) -> HybridSelection:
    """Compare direct NCE with Drawing followed by NCE for one chunk.

    drawing_overhead_bytes models the transform-length field required by the
    nested representation. A tie is resolved in favor of direct NCE to avoid
    unnecessary transform and decode work.
    """
    raw = bytes(raw)
    if len(raw) > MAX_RAW_BYTES:
        raise ValueError("chunk exceeds Hybrid selector input limit")
    if not 0 <= drawing_overhead_bytes <= MAX_DRAWING_OVERHEAD:
        raise ValueError("invalid Drawing descriptor overhead")

    direct_payload = bytes(nce_encode(raw))
    if drawing_encode is None:
        from . import drawing_v1

        drawing_encode = lambda data: drawing_v1.encode_adaptive(data)[0]

    transformed = drawing_encode(raw)
    drawing_candidate_bytes = None
    if transformed is not None:
        transformed = bytes(transformed)
        nested_payload = bytes(nce_encode(transformed))
        drawing_candidate_bytes = drawing_overhead_bytes + len(nested_payload)
        if drawing_candidate_bytes < len(direct_payload):
            return HybridSelection(
                strategy="drawing+nce",
                payload=nested_payload,
                original_size=len(raw),
                intermediate_size=len(transformed),
                source_crc32=zlib.crc32(raw) & 0xFFFFFFFF,
                baseline_payload_bytes=len(direct_payload),
                drawing_candidate_bytes=drawing_candidate_bytes,
                selected_payload_bytes=drawing_candidate_bytes,
                drawing_overhead_bytes=drawing_overhead_bytes,
            )

    return HybridSelection(
        strategy="nce",
        payload=direct_payload,
        original_size=len(raw),
        intermediate_size=0,
        source_crc32=zlib.crc32(raw) & 0xFFFFFFFF,
        baseline_payload_bytes=len(direct_payload),
        drawing_candidate_bytes=drawing_candidate_bytes,
        selected_payload_bytes=len(direct_payload),
        drawing_overhead_bytes=drawing_overhead_bytes,
    )


def decode_selected(
    selection: HybridSelection,
    nce_decode: Decoder,
    *,
    drawing_decode: Decoder | None = None,
) -> bytes:
    """Decode a selection and verify size plus CRC32 against the source."""
    if not isinstance(selection, HybridSelection):
        raise HybridSelectionError("invalid Hybrid selection object")
    if selection.original_size < 0 or selection.original_size > MAX_RAW_BYTES:
        raise HybridSelectionError("declared output size exceeds Hybrid limit")

    if selection.strategy == "nce":
        if selection.intermediate_size != 0:
            raise HybridSelectionError("direct NCE selection has an unexpected intermediate size")
        restored = bytes(nce_decode(selection.payload, selection.original_size))
    elif selection.strategy == "drawing+nce":
        if drawing_decode is None:
            raise HybridSelectionError("Drawing decoder is required for this selection")
        if not 0 <= selection.intermediate_size <= MAX_RAW_BYTES * 4:
            raise HybridSelectionError("invalid Drawing intermediate size")
        intermediate = bytes(nce_decode(selection.payload, selection.intermediate_size))
        if len(intermediate) != selection.intermediate_size:
            raise HybridSelectionError("inner NCE output size mismatch")
        restored = bytes(drawing_decode(intermediate, selection.original_size))
    else:
        raise HybridSelectionError("unknown Hybrid strategy")

    if len(restored) != selection.original_size:
        raise HybridSelectionError("Hybrid output size mismatch")
    if (zlib.crc32(restored) & 0xFFFFFFFF) != selection.source_crc32:
        raise HybridSelectionError("Hybrid output checksum mismatch")
    return restored


__all__ = [
    "MAX_RAW_BYTES",
    "HybridSelection",
    "HybridSelectionError",
    "select_chunk",
    "decode_selected",
]

"""Generic lossless transform selector for NCE research.

Transforms are injected as exact encode/decode callables. Every complete
candidate is compared against direct NCE output, including descriptor bytes.
A transform wins only when its complete nested payload is strictly smaller.
This module is not wired into the .nce archive writer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable
import zlib

MAX_RAW_BYTES = 4 * 1024 * 1024
MAX_TRANSFORM_BYTES = 16 * 1024 * 1024
MAX_DESCRIPTOR_BYTES = 64 * 1024

Encoder = Callable[[bytes], bytes]
TransformEncoder = Callable[[bytes], bytes | None]
TransformDecoder = Callable[[bytes, int], bytes]


class MultiTransformError(ValueError):
    """Invalid transform definition, selection, or decode result."""


@dataclass(frozen=True)
class TransformSpec:
    name: str
    encode: TransformEncoder
    decode: TransformDecoder
    descriptor_bytes: int = 4
    complexity_rank: int = 1

    def __post_init__(self) -> None:
        if not self.name or self.name == "NCE":
            raise MultiTransformError("transform name must be non-empty and not 'NCE'")
        if not 0 <= self.descriptor_bytes <= MAX_DESCRIPTOR_BYTES:
            raise MultiTransformError("invalid transform descriptor size")
        if self.complexity_rank < 0:
            raise MultiTransformError("complexity rank must be non-negative")


@dataclass(frozen=True)
class CandidateSize:
    name: str
    payload_bytes: int | None
    transform_bytes: int
    descriptor_bytes: int
    selected: bool


@dataclass(frozen=True)
class MultiTransformSelection:
    strategy: str
    payload: bytes
    original_size: int
    intermediate_size: int
    source_crc32: int
    baseline_payload_bytes: int
    selected_payload_bytes: int
    candidates: tuple[CandidateSize, ...]

    @property
    def transformed(self) -> bool:
        return self.strategy != "NCE"

    @property
    def saved_bytes(self) -> int:
        return self.baseline_payload_bytes - self.selected_payload_bytes


def select_chunk(
    raw: bytes,
    nce_encode: Encoder,
    transforms: Iterable[TransformSpec],
) -> MultiTransformSelection:
    """Choose the smallest complete candidate; strict ties prefer NCE."""
    raw = bytes(raw)
    if len(raw) > MAX_RAW_BYTES:
        raise MultiTransformError("input chunk exceeds selector limit")

    direct_payload = bytes(nce_encode(raw))
    best_name = "NCE"
    best_payload = direct_payload
    best_intermediate_size = 0
    best_total = len(direct_payload)
    measured: list[CandidateSize] = [
        CandidateSize("NCE", len(direct_payload), 0, 0, True)
    ]
    names: set[str] = {"NCE"}

    for spec in transforms:
        if not isinstance(spec, TransformSpec):
            raise MultiTransformError("all transforms must be TransformSpec instances")
        if spec.name in names:
            raise MultiTransformError(f"duplicate transform name: {spec.name}")
        names.add(spec.name)

        transformed = spec.encode(raw)
        if transformed is None:
            measured.append(CandidateSize(spec.name, None, 0, spec.descriptor_bytes, False))
            continue
        transformed = bytes(transformed)
        if len(transformed) > MAX_TRANSFORM_BYTES:
            measured.append(CandidateSize(spec.name, None, len(transformed), spec.descriptor_bytes, False))
            continue

        nested_payload = bytes(nce_encode(transformed))
        total_cost = len(nested_payload) + spec.descriptor_bytes
        is_selected = total_cost < best_total
        measured.append(CandidateSize(
            spec.name, total_cost, len(transformed), spec.descriptor_bytes, is_selected
        ))
        if is_selected:
            best_name = spec.name
            best_payload = nested_payload
            best_intermediate_size = len(transformed)
            best_total = total_cost
            # Clear previous selection markers; strict size improvement means
            # earlier candidates are no longer the selected strategy.
            measured = [
                CandidateSize(row.name, row.payload_bytes, row.transform_bytes,
                              row.descriptor_bytes, row.name == best_name)
                for row in measured
            ]

    if best_name == "NCE":
        # CandidateSize NCE remains selected; all transforms that did not win
        # remain false.
        measured = [
            CandidateSize(row.name, row.payload_bytes, row.transform_bytes,
                          row.descriptor_bytes, row.name == "NCE")
            for row in measured
        ]

    return MultiTransformSelection(
        strategy=best_name,
        payload=best_payload,
        original_size=len(raw),
        intermediate_size=best_intermediate_size,
        source_crc32=zlib.crc32(raw) & 0xFFFFFFFF,
        baseline_payload_bytes=len(direct_payload),
        selected_payload_bytes=best_total,
        candidates=tuple(measured),
    )


def decode_selected(
    selection: MultiTransformSelection,
    nce_decode: Callable[[bytes, int], bytes],
    transform_decoders: dict[str, TransformDecoder],
) -> bytes:
    """Decode the chosen route and validate original length plus CRC32."""
    if not isinstance(selection, MultiTransformSelection):
        raise MultiTransformError("invalid multi-transform selection object")
    if not 0 <= selection.original_size <= MAX_RAW_BYTES:
        raise MultiTransformError("declared output size exceeds selector limit")

    if selection.strategy == "NCE":
        if selection.intermediate_size != 0:
            raise MultiTransformError("direct NCE selection has intermediate metadata")
        restored = bytes(nce_decode(selection.payload, selection.original_size))
    else:
        decoder = transform_decoders.get(selection.strategy)
        if decoder is None:
            raise MultiTransformError(f"decoder is not registered for {selection.strategy}")
        if not 0 <= selection.intermediate_size <= MAX_TRANSFORM_BYTES:
            raise MultiTransformError("intermediate size exceeds selector limit")
        intermediate = bytes(nce_decode(selection.payload, selection.intermediate_size))
        if len(intermediate) != selection.intermediate_size:
            raise MultiTransformError("nested NCE output size mismatch")
        restored = bytes(decoder(intermediate, selection.original_size))

    if len(restored) != selection.original_size:
        raise MultiTransformError("restored output size mismatch")
    if (zlib.crc32(restored) & 0xFFFFFFFF) != selection.source_crc32:
        raise MultiTransformError("restored output checksum mismatch")
    return restored


__all__ = [
    "MAX_RAW_BYTES", "MAX_TRANSFORM_BYTES", "MultiTransformError",
    "TransformSpec", "CandidateSize", "MultiTransformSelection",
    "select_chunk", "decode_selected",
]

#!/usr/bin/env python3
"""Drawing Pattern Canvas v1: multiscale line templates with exact residuals.

This is an experimental, lossless text transform. A detector recognizes stable
line structure and bounded variable fields; templates are the coarse sketch,
captured field values and unmatched lines are the residual, and decode expands
the sketch plus residuals into the exact source bytes.

No semantic text is invented. The painter profile changes detection effort,
not restoration accuracy. This module is not wired into the stable NCE writer.
"""
from __future__ import annotations

from collections import defaultdict
import re
import struct
import zlib

MAGIC = b"DPT1"
VERSION = 1
COLUMNAR_VERSION = 2
WORD_SLOT_VERSION = 3
COLUMNAR_WORD_VERSION = 4
COLUMNAR_DELTA_VERSION = 5
COLUMNAR_WORD_DELTA_VERSION = 6
_HEADER = struct.Struct("<4sBBBBIIII")
MAX_RAW_BYTES = 4 * 1024 * 1024
MAX_ENCODED_BYTES = 8 * 1024 * 1024
MAX_LINES = 262_144
MAX_TEMPLATES = 4_096
MAX_PARTS_PER_LINE = 65_535
MAX_TOKEN_BYTES = 1 * 1024 * 1024

# Part kinds stored inside a template.
_LITERAL = 0
_SLOT = 1
_DIGITS = 1
_HEX = 2
_ALNUM_ID = 3
_WORD = 4  # variable Unicode/ASCII identifier-like word token
_DELTA_DIGITS = 5  # columnar sequence of fixed-width decimal values

_TOKEN_RE = re.compile(r"(?:\w+|[^\w\s]+|\s+)", re.UNICODE)
_HEX_RE = re.compile(r"(?i)[0-9a-f]{8,}\Z")
_ID_RE = re.compile(r"(?i)(?=[a-z0-9_]{6,}\Z)(?=.*[a-z])(?=.*[0-9])[a-z0-9_]+\Z")

_PROFILES = {
    "fast": {"id": 1, "min_occurrences": 3, "max_candidates": 64, "hex": False, "ids": False, "words": False},
    "balanced": {"id": 2, "min_occurrences": 2, "max_candidates": 256, "hex": True, "ids": False},
    "master": {"id": 3, "min_occurrences": 2, "max_candidates": 4096, "hex": True, "ids": True},
}
_PROFILE_BY_ID = {value["id"]: name for name, value in _PROFILES.items()}


class DrawingPatternError(ValueError):
    """Malformed, unsupported or over-limit Drawing Pattern payload."""


def _put_uvarint(value: int, out: bytearray) -> None:
    if value < 0 or value > 0xFFFFFFFF:
        raise ValueError("varint outside uint32 range")
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)


def _get_uvarint(data: bytes, pos: int, *, limit: int = 0xFFFFFFFF) -> tuple[int, int]:
    value = 0
    shift = 0
    for _ in range(5):
        if pos >= len(data):
            raise DrawingPatternError("truncated varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            if value > limit:
                raise DrawingPatternError("varint exceeds permitted limit")
            return value, pos
        shift += 7
    raise DrawingPatternError("overlong varint")


def _varint_size(value: int) -> int:
    size = 1
    while value >= 0x80:
        size += 1
        value >>= 7
    return size


def _delta_column_plan(values: list[bytes]) -> tuple[int, int, list[int]] | None:
    """Return (fixed_width, first_value, signed_deltas) when delta coding wins."""
    if len(values) < 3:
        return None
    width = len(values[0])
    if width < 2 or width > 10 or any(len(value) != width for value in values):
        return None
    numbers: list[int] = []
    for value in values:
        if not value.isascii() or not value.isdigit():
            return None
        number = int(value)
        if number > 0x7FFFFFFF:
            return None
        numbers.append(number)

    deltas = [current - previous for previous, current in zip(numbers, numbers[1:])]
    if any(delta < -0x80000000 or delta > 0x7FFFFFFF for delta in deltas):
        return None
    zigzag = [delta * 2 if delta >= 0 else (-delta * 2) - 1 for delta in deltas]
    delta_size = _varint_size(width) + _varint_size(numbers[0]) + sum(
        _varint_size(value) for value in zigzag
    )
    literal_size = sum(_varint_size(len(value)) + len(value) for value in values)
    if delta_size >= literal_size:
        return None
    return width, numbers[0], deltas


def _slot_kind(
    token: bytes, profile: str, *, allow_words: bool = False
) -> int | None:
    try:
        text = token.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None
    if text.isascii() and text.isdigit() and text:
        return _DIGITS
    settings = _PROFILES[profile]
    if text.isascii() and settings["hex"] and _HEX_RE.fullmatch(text):
        return _HEX
    if text.isascii() and settings["ids"] and _ID_RE.fullmatch(text):
        return _ALNUM_ID
    if allow_words and text.isidentifier():
        return _WORD
    return None


def _tokenize_line(line: bytes) -> list[bytes] | None:
    try:
        text = line.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None
    parts = [part.encode("utf-8") for part in _TOKEN_RE.findall(text)]
    if not parts or b"".join(parts) != line:
        return None
    return parts


def _template_parts(shape: tuple[tuple[int, bytes | int], ...]) -> list[bytes | int]:
    return [value for _tag, value in shape]


def _template_definition_size(parts: list[bytes | int]) -> int:
    size = _varint_size(len(parts))
    for part in parts:
        if isinstance(part, bytes):
            size += 1 + _varint_size(len(part)) + len(part)
        else:
            size += 2  # part tag + one-byte slot kind
    return size


def _literal_record_size(line: bytes) -> int:
    return 1 + _varint_size(len(line)) + len(line)


def _reference_record_size(template_id: int, slots: list[bytes]) -> int:
    return 1 + _varint_size(template_id) + sum(
        _varint_size(len(value)) + len(value) for value in slots
    )


def encode_with_report(
    raw: bytes, *, profile: str = "balanced", layout: str = "interleaved",
    categorical_words: bool = False, numeric_deltas: bool = False,
) -> tuple[bytes | None, dict]:
    """Encode a structured-text sketch plus exact residual values.

    Profiles:
      fast: decimal fields and repeated lines, lower search effort.
        balanced: also recognizes long hexadecimal fields.
      master: also recognizes mixed alphanumeric identifiers and searches more
              candidate patterns.
    categorical_words:
      optional lossless experiment that treats varying identifier-like UTF-8
      words as residual slots. Disabled by default; use only for A/B tests.

    Every variable token is stored verbatim. Lines that do not match a selected
    template are stored verbatim as literal residual records.
    """
    if profile not in _PROFILES:
        raise ValueError(f"profile must be one of {tuple(_PROFILES)}")
    if layout not in ("interleaved", "columnar"):
        raise ValueError("layout must be 'interleaved' or 'columnar'")
    if not isinstance(categorical_words, bool):
        raise TypeError("categorical_words must be bool")
    if not isinstance(numeric_deltas, bool):
        raise TypeError("numeric_deltas must be bool")
    raw = bytes(raw)
    if not raw or len(raw) > MAX_RAW_BYTES:
        return None, {
            "eligible": False,
            "reason": "empty or over-limit input",
            "profile": profile,
        }
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None, {
            "eligible": False,
            "reason": "input is not valid UTF-8",
            "profile": profile,
        }

    lines = text.splitlines(keepends=True)
    if len(lines) > MAX_LINES or b"".join(line.encode("utf-8") for line in lines) != raw:
        return None, {
            "eligible": False,
            "reason": "line count or exact line reconstruction limit",
            "profile": profile,
        }
    if not lines:
        return None, {"eligible": False, "reason": "no line records", "profile": profile}

    settings = _PROFILES[profile]
    groups: dict[tuple, list[tuple[int, bytes, list[bytes]]]] = defaultdict(list)
    for line_index, text_line in enumerate(lines):
        line = text_line.encode("utf-8")
        tokens = _tokenize_line(line)
        if tokens is None:
            continue
        shape_items: list[tuple[int, bytes | int]] = []
        slots: list[bytes] = []
        for token in tokens:
            kind = _slot_kind(token, profile, allow_words=categorical_words)
            if kind is None:
                shape_items.append((_LITERAL, token))
            else:
                shape_items.append((_SLOT, kind))
                slots.append(token)
        shape = tuple(shape_items)
        groups[shape].append((line_index, line, slots))

    # A field that has the same exact bytes in every occurrence is structural,
    # not residual data. Fold it into the template once before scoring candidates.
    refined_groups: dict[tuple, list[tuple[int, bytes, list[bytes]]]] = defaultdict(list)
    constant_slots_literalized = 0
    for shape, occurrences in groups.items():
        slot_count = sum(1 for tag, _value in shape if tag == _SLOT)
        stable_values: dict[int, bytes] = {}
        for slot_index in range(slot_count):
            first_value = occurrences[0][2][slot_index]
            if all(row[2][slot_index] == first_value for row in occurrences[1:]):
                stable_values[slot_index] = first_value

        if not stable_values:
            refined_groups[shape].extend(occurrences)
            continue

        refined_shape: list[tuple[int, bytes | int]] = []
        current_slot = 0
        for tag, value in shape:
            if tag == _SLOT:
                if current_slot in stable_values:
                    refined_shape.append((_LITERAL, stable_values[current_slot]))
                else:
                    refined_shape.append((_SLOT, value))
                current_slot += 1
            else:
                refined_shape.append((tag, value))

        for line_index, line, slots in occurrences:
            residual_slots = [
                value for index, value in enumerate(slots)
                if index not in stable_values
            ]
            refined_groups[tuple(refined_shape)].append(
                (line_index, line, residual_slots)
            )
        constant_slots_literalized += len(stable_values)

    groups = refined_groups
    candidates = []
    for shape, occurrences in groups.items():
        if len(occurrences) < settings["min_occurrences"]:
            continue
        parts = _template_parts(shape)
        literal_cost = sum(_literal_record_size(line) for _, line, _ in occurrences)
        template_cost = _template_definition_size(parts)
        # Reference overhead is recalculated with the real template ID below.
        ref_cost = sum(_reference_record_size(0, slots) for _, _, slots in occurrences)
        gross_saving = literal_cost - template_cost - ref_cost
        if gross_saving > 0:
            candidates.append((gross_saving, shape, occurrences, parts))

    # Consider the most profitable exact templates first. All ties are stable
    # under Python's insertion-ordered dictionaries and deterministic input.
    candidates.sort(key=lambda row: row[0], reverse=True)
    candidates = candidates[:settings["max_candidates"]]

    selected = []
    line_to_template: dict[int, tuple[int, list[bytes]]] = {}
    for _gross, shape, occurrences, parts in candidates:
        if len(selected) >= MAX_TEMPLATES:
            break
        template_id = len(selected)
        saving = (
            sum(_literal_record_size(line) for _, line, _ in occurrences)
            - _template_definition_size(parts)
            - sum(_reference_record_size(template_id, slots) for _, _, slots in occurrences)
        )
        if saving <= 0:
            continue
        selected.append(parts)
        for line_index, _line, slots in occurrences:
            line_to_template[line_index] = (template_id, slots)

    # Keep painted rows in source order for columnar storage and per-slot deltas.
    columnar_rows: list[list[list[bytes]]] = [[] for _ in selected]
    if layout == "columnar":
        for line_index in range(len(lines)):
            match = line_to_template.get(line_index)
            if match is not None:
                template_id, slots = match
                columnar_rows[template_id].append(slots)

    delta_columns: dict[tuple[int, int], tuple[int, int, list[int]]] = {}
    delta_digit_columns = 0
    if layout == "columnar" and numeric_deltas:
        for template_id, parts in enumerate(selected):
            rows = columnar_rows[template_id]
            slot_index = 0
            for part_index, part in enumerate(parts):
                if isinstance(part, int):
                    if part == _DIGITS:
                        values = [row[slot_index] for row in rows]
                        plan = _delta_column_plan(values)
                        if plan is not None:
                            parts[part_index] = _DELTA_DIGITS
                            delta_columns[(template_id, slot_index)] = plan
                            delta_digit_columns += 1
                    slot_index += 1

    has_word_slots = any(_WORD in parts for parts in selected)
    has_delta_slots = any(_DELTA_DIGITS in parts for parts in selected)
    if layout == "interleaved":
        wire_version = WORD_SLOT_VERSION if has_word_slots else VERSION
    elif has_delta_slots:
        wire_version = (
            COLUMNAR_WORD_DELTA_VERSION if has_word_slots else COLUMNAR_DELTA_VERSION
        )
    else:
        wire_version = COLUMNAR_WORD_VERSION if has_word_slots else COLUMNAR_VERSION

    out = bytearray(_HEADER.pack(
        MAGIC, wire_version, settings["id"], 0, 0,
        len(raw), len(lines), len(selected), zlib.crc32(raw) & 0xFFFFFFFF,
    ))
    for parts in selected:
        _put_uvarint(len(parts), out)
        for part in parts:
            if isinstance(part, bytes):
                out.append(_LITERAL)
                _put_uvarint(len(part), out)
                out.extend(part)
            else:
                out.extend((_SLOT, int(part)))

    residual_bytes = 0
    painted_lines = 0
    for line_index, text_line in enumerate(lines):
        line = text_line.encode("utf-8")
        match = line_to_template.get(line_index)
        if match is None:
            out.append(0)
            _put_uvarint(len(line), out)
            out.extend(line)
            residual_bytes += len(line)
        else:
            template_id, slots = match
            out.append(1)
            _put_uvarint(template_id, out)
            if layout == "interleaved":
                for value in slots:
                    _put_uvarint(len(value), out)
                    out.extend(value)
            else:
                pass  # rows were collected before template and delta planning
            residual_bytes += sum(len(value) for value in slots)
            painted_lines += 1

    # Version 2 groups each variable field by template and slot position.
    # Line references remain in exact source order; only residual storage moves.
    if layout == "columnar":
        for template_id, parts in enumerate(selected):
            slot_index = 0
            for part in parts:
                if not isinstance(part, int):
                    continue
                rows = columnar_rows[template_id]
                if part == _DELTA_DIGITS:
                    width, first_value, deltas = delta_columns[(template_id, slot_index)]
                    _put_uvarint(width, out)
                    _put_uvarint(first_value, out)
                    for delta in deltas:
                        zigzag = delta * 2 if delta >= 0 else (-delta * 2) - 1
                        _put_uvarint(zigzag, out)
                else:
                    for slots in rows:
                        value = slots[slot_index]
                        _put_uvarint(len(value), out)
                        out.extend(value)
                slot_index += 1

    payload = bytes(out)
    report = {
        "eligible": True,
        "algorithm": (
            "DPT1-template-residual-word-v3" if has_word_slots else "DPT1-template-residual-v1"
        ) if layout == "interleaved" else (
            "DPT1-template-residual-columnar-word-delta-v6"
            if has_word_slots and has_delta_slots else (
                "DPT1-template-residual-columnar-delta-v5" if has_delta_slots else (
                    "DPT1-template-residual-columnar-word-v4"
                    if has_word_slots else "DPT1-template-residual-columnar-v2"
                )
            )
        ),
        "wire_version": wire_version,
        "layout": layout,
        "profile": profile,
        "profile_id": settings["id"],
        "raw_bytes": len(raw),
        "encoded_bytes": len(payload),
        "saved_bytes": len(raw) - len(payload),
        "saved_percent": round((len(raw) - len(payload)) * 100.0 / len(raw), 4),
        "template_count": len(selected),
        "painted_lines": painted_lines,
        "residual_lines": len(lines) - painted_lines,
        "residual_value_bytes": residual_bytes,
        "constant_slots_literalized": constant_slots_literalized,
        "categorical_word_slots": sum(
            1 for parts in selected for part in parts if part == _WORD
        ),
        "categorical_words_enabled": categorical_words,
        "numeric_deltas_requested": numeric_deltas,
        "numeric_deltas_enabled": bool(delta_digit_columns),
        "delta_digit_columns": delta_digit_columns,
        "candidate_shapes_considered": len(candidates),
    }
    if len(payload) >= len(raw):
        report["eligible"] = False
        report["reason"] = "complete Drawing Pattern payload is not smaller than RAW"
        return None, report
    return payload, report


def encode(
    raw: bytes, *, profile: str = "balanced", layout: str = "interleaved",
    categorical_words: bool = False, numeric_deltas: bool = False,
) -> bytes | None:
    """Convenience encoder; returns None unless the complete transform shrinks."""
    return encode_with_report(
        raw, profile=profile, layout=layout, categorical_words=categorical_words,
        numeric_deltas=numeric_deltas,
    )[0]


def _decode_columnar(
    data: bytes,
    pos: int,
    templates: list[list[bytes | int]],
    line_count: int,
    raw_size: int,
    profile_id: int,
    checksum: int,
    *,
    allow_words: bool,
    allow_delta: bool,
) -> bytes:
    """Decode columnar row references followed by template-major slot columns."""
    records: list[tuple[int, bytes | int]] = []
    occurrences: list[list[int]] = [[] for _ in templates]
    slot_record_count = 0

    for line_index in range(line_count):
        if pos >= len(data):
            raise DrawingPatternError("missing Drawing Pattern line record")
        tag = data[pos]
        pos += 1
        if tag == 0:
            size, pos = _get_uvarint(data, pos, limit=raw_size)
            if pos + size > len(data):
                raise DrawingPatternError("truncated literal residual line")
            records.append((0, data[pos:pos + size]))
            pos += size
        elif tag == 1:
            template_id, pos = _get_uvarint(data, pos, limit=max(0, len(templates) - 1))
            if template_id >= len(templates):
                raise DrawingPatternError("template reference outside table")
            records.append((1, template_id))
            occurrences[template_id].append(line_index)
            slot_record_count += sum(
                1 for part in templates[template_id] if isinstance(part, int)
            )
            if slot_record_count > raw_size:
                raise DrawingPatternError("too many columnar slot records")
        else:
            raise DrawingPatternError("unknown Drawing Pattern line record")

    values_by_template: list[list[list[bytes]]] = []
    profile = _PROFILE_BY_ID[profile_id]
    for template_id, parts in enumerate(templates):
        slot_kinds = [part for part in parts if isinstance(part, int)]
        rows = [[] for _ in occurrences[template_id]]
        for kind in slot_kinds:
            if kind == _DELTA_DIGITS:
                if not allow_delta or not rows:
                    raise DrawingPatternError("delta digit slot is not permitted or has no rows")
                width, pos = _get_uvarint(data, pos, limit=10)
                first_value, pos = _get_uvarint(data, pos, limit=0x7FFFFFFF)
                if width < 2 or len(str(first_value)) > width:
                    raise DrawingPatternError("invalid delta digit column header")
                number = first_value
                first_bytes = str(number).zfill(width).encode("ascii")
                rows[0].append(first_bytes)
                for row_index in range(1, len(rows)):
                    zigzag, pos = _get_uvarint(data, pos, limit=0xFFFFFFFF)
                    delta = (zigzag >> 1) ^ -(zigzag & 1)
                    number += delta
                    if number < 0 or number > 0x7FFFFFFF or len(str(number)) > width:
                        raise DrawingPatternError("delta digit reconstruction outside width")
                    value = str(number).zfill(width).encode("ascii")
                    rows[row_index].append(value)
                continue
            for row_values in rows:
                size, pos = _get_uvarint(data, pos, limit=MAX_TOKEN_BYTES)
                if size == 0 or pos + size > len(data):
                    raise DrawingPatternError("invalid columnar residual slot")
                value = data[pos:pos + size]
                pos += size
                try:
                    value.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise DrawingPatternError("columnar residual slot is not UTF-8") from exc
                if _slot_kind(value, profile, allow_words=allow_words) != kind:
                    raise DrawingPatternError("columnar residual value does not match slot type")
                row_values.append(value)
        values_by_template.append(rows)

    if pos != len(data):
        raise DrawingPatternError("trailing bytes after columnar Drawing Pattern payload")

    output = bytearray()
    occurrence_cursor = [0] * len(templates)
    for tag, value in records:
        if tag == 0:
            output.extend(value)  # type: ignore[arg-type]
        else:
            template_id = int(value)
            row_index = occurrence_cursor[template_id]
            occurrence_cursor[template_id] += 1
            row_values = values_by_template[template_id][row_index]
            slot_index = 0
            for part in templates[template_id]:
                if isinstance(part, bytes):
                    output.extend(part)
                else:
                    output.extend(row_values[slot_index])
                    slot_index += 1
        if len(output) > raw_size:
            raise DrawingPatternError("Drawing Pattern expansion exceeds declared size")

    if len(output) != raw_size or (zlib.crc32(output) & 0xFFFFFFFF) != checksum:
        raise DrawingPatternError("Drawing Pattern output checksum/size mismatch")
    return bytes(output)


def decode(encoded: bytes, expected_size: int | None = None) -> bytes:
    """Decode DPT1 exactly, expanding templates and applying literal residuals."""
    encoded = bytes(encoded)
    if len(encoded) < _HEADER.size or len(encoded) > MAX_ENCODED_BYTES:
        raise DrawingPatternError("truncated or over-limit Drawing Pattern payload")
    magic, version, profile_id, flags, reserved, raw_size, line_count, template_count, crc = (
        _HEADER.unpack_from(encoded)
    )
    if (
        magic != MAGIC or version not in (
            VERSION, COLUMNAR_VERSION, WORD_SLOT_VERSION, COLUMNAR_WORD_VERSION,
            COLUMNAR_DELTA_VERSION, COLUMNAR_WORD_DELTA_VERSION
        )
        or profile_id not in _PROFILE_BY_ID
        or flags != 0 or reserved != 0
    ):
        raise DrawingPatternError("unsupported or invalid Drawing Pattern header")
    if raw_size > MAX_RAW_BYTES or line_count > MAX_LINES or template_count > MAX_TEMPLATES:
        raise DrawingPatternError("Drawing Pattern declared sizes exceed limits")
    if expected_size is not None and raw_size != expected_size:
        raise DrawingPatternError("Drawing Pattern original-size mismatch")

    pos = _HEADER.size
    templates: list[list[bytes | int]] = []
    total_template_parts = 0
    for _ in range(template_count):
        part_count, pos = _get_uvarint(encoded, pos, limit=MAX_PARTS_PER_LINE)
        total_template_parts += part_count
        if total_template_parts > MAX_LINES * 4:
            raise DrawingPatternError("too many template parts")
        parts: list[bytes | int] = []
        slot_count = 0
        for _part in range(part_count):
            if pos >= len(encoded):
                raise DrawingPatternError("truncated template part")
            tag = encoded[pos]
            pos += 1
            if tag == _LITERAL:
                size, pos = _get_uvarint(encoded, pos, limit=MAX_TOKEN_BYTES)
                if size == 0 or pos + size > len(encoded):
                    raise DrawingPatternError("invalid template literal")
                value = encoded[pos:pos + size]
                pos += size
                try:
                    value.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise DrawingPatternError("template literal is not UTF-8") from exc
                parts.append(value)
            elif tag == _SLOT:
                allowed_slots = (_DIGITS, _HEX, _ALNUM_ID)
                if version in (WORD_SLOT_VERSION, COLUMNAR_WORD_VERSION, COLUMNAR_WORD_DELTA_VERSION):
                    allowed_slots += (_WORD,)
                if version in (COLUMNAR_DELTA_VERSION, COLUMNAR_WORD_DELTA_VERSION):
                    allowed_slots += (_DELTA_DIGITS,)
                if pos >= len(encoded) or encoded[pos] not in allowed_slots:
                    raise DrawingPatternError("unknown template slot kind")
                parts.append(encoded[pos])
                pos += 1
                slot_count += 1
            else:
                raise DrawingPatternError("unknown template part tag")
        if part_count == 0:
            raise DrawingPatternError("empty template")
        templates.append(parts)

    if version in (
        COLUMNAR_VERSION, COLUMNAR_WORD_VERSION,
        COLUMNAR_DELTA_VERSION, COLUMNAR_WORD_DELTA_VERSION,
    ):
        return _decode_columnar(
            encoded, pos, templates, line_count, raw_size, profile_id, crc,
            allow_words=version in (COLUMNAR_WORD_VERSION, COLUMNAR_WORD_DELTA_VERSION),
            allow_delta=version in (COLUMNAR_DELTA_VERSION, COLUMNAR_WORD_DELTA_VERSION),
        )

    output = bytearray()
    for _line in range(line_count):
        if pos >= len(encoded):
            raise DrawingPatternError("missing Drawing Pattern line record")
        tag = encoded[pos]
        pos += 1
        if tag == 0:
            size, pos = _get_uvarint(encoded, pos, limit=MAX_RAW_BYTES)
            if pos + size > len(encoded):
                raise DrawingPatternError("truncated literal residual line")
            output.extend(encoded[pos:pos + size])
            pos += size
        elif tag == 1:
            template_id, pos = _get_uvarint(encoded, pos, limit=max(0, template_count - 1))
            parts = templates[template_id]
            for part in parts:
                if isinstance(part, bytes):
                    output.extend(part)
                else:
                    size, pos = _get_uvarint(encoded, pos, limit=MAX_TOKEN_BYTES)
                    if size == 0 or pos + size > len(encoded):
                        raise DrawingPatternError("invalid residual slot value")
                    value = encoded[pos:pos + size]
                    pos += size
                    try:
                        value.decode("utf-8", errors="strict")
                    except UnicodeDecodeError as exc:
                        raise DrawingPatternError("residual slot is not UTF-8") from exc
                    if _slot_kind(
                        value, _PROFILE_BY_ID[profile_id],
                        allow_words=version == WORD_SLOT_VERSION,
                    ) != part:
                        raise DrawingPatternError("residual value does not match template slot type")
                    output.extend(value)
        else:
            raise DrawingPatternError("unknown Drawing Pattern line record")

        if len(output) > raw_size:
            raise DrawingPatternError("Drawing Pattern expansion exceeds declared size")

    if pos != len(encoded):
        raise DrawingPatternError("trailing bytes after Drawing Pattern payload")
    if len(output) != raw_size or (zlib.crc32(output) & 0xFFFFFFFF) != crc:
        raise DrawingPatternError("Drawing Pattern output checksum/size mismatch")
    return bytes(output)


__all__ = [
    "MAGIC", "VERSION", "COLUMNAR_VERSION", "WORD_SLOT_VERSION",
    "COLUMNAR_WORD_VERSION", "COLUMNAR_DELTA_VERSION",
    "COLUMNAR_WORD_DELTA_VERSION", "DrawingPatternError",
    "encode", "encode_with_report", "decode",
]

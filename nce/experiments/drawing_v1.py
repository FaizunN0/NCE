#!/usr/bin/env python3
"""Drawing v1: reversible token dictionary + Re-Pair grammar graph.

This is an EXPERIMENTAL transform, not an NCE archive codec. It is designed to
be evaluated as a pre-transform before the existing NCE codecs. The terminal
vocabulary stores each distinct surface atom once; grammar nodes store repeated
adjacent structure; the root stream preserves the exact source order.

Only valid UTF-8 text is eligible. Non-text/binary chunks should bypass Drawing.
No NLP guess is used to reconstruct text: decoding expands the grammar DAG back
to the exact token byte sequence and verifies both length and CRC32.
"""
from __future__ import annotations

from collections import Counter
import re
import struct
import zlib

MAGIC = b"DRW1"
VERSION = 1
ADAPTIVE_VERSION = 2
_HEADER = struct.Struct("<4sBBHIIIIII")
_TOKEN_RE = re.compile(r"(?:\w+|[^\w\s]+)\s*|\s+", re.UNICODE)

# Resource limits are deliberately independent of untrusted header fields.
MAX_RAW_BYTES = 4 * 1024 * 1024
MAX_TOKENS = 262_144
MAX_VOCAB = 65_535
MAX_RULES = 2  # stable v1 default
MAX_ADAPTIVE_RULES = 8  # compatibility ceiling for adaptive DRW1 v2
MAX_DRAWING_V3_RULES = 24  # expanded experimental grammar ceiling
PAIR_CANDIDATES_V3 = 256  # wider pair shortlist than the v1/v2 encoder
DRAWING_V3_VERSION = 3
MAX_TOKEN_BYTES = 1 * 1024 * 1024
MAX_EXPANSION_DEPTH = 256
PAIR_CANDIDATES = 24


class DrawingError(ValueError):
    """Malformed, unsupported or over-limit Drawing payload."""


def _put_uvarint(value: int, out: bytearray) -> None:
    if value < 0:
        raise ValueError("varint must be non-negative")
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)


def _get_uvarint(data: bytes, pos: int, *, limit: int = 0xFFFFFFFF) -> tuple[int, int]:
    value = 0
    shift = 0
    for _ in range(5):
        if pos >= len(data):
            raise DrawingError("truncated varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            if value > limit:
                raise DrawingError("varint exceeds permitted limit")
            return value, pos
        shift += 7
    raise DrawingError("overlong varint")


def _varint_size(value: int) -> int:
    size = 1
    while value >= 0x80:
        value >>= 7
        size += 1
    return size


def _tokenize(raw: bytes) -> list[bytes] | None:
    if len(raw) > MAX_RAW_BYTES:
        return None
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None
    tokens = [part.encode("utf-8") for part in _TOKEN_RE.findall(text)]
    if len(tokens) > MAX_TOKENS or b"".join(tokens) != raw:
        return None
    return tokens


def _replace_pair(seq: list[int], pair: tuple[int, int], symbol: int) -> list[int]:
    a, b = pair
    out: list[int] = []
    i = 0
    stop = len(seq) - 1
    while i < stop:
        if seq[i] == a and seq[i + 1] == b:
            out.append(symbol)
            i += 2
        else:
            out.append(seq[i])
            i += 1
    if i < len(seq):
        out.append(seq[i])
    return out


def _build_grammar(tokens: list[bytes], max_rules: int = MAX_RULES) -> tuple[list[bytes], list[tuple[int, int]], list[int]]:
    if not 0 <= max_rules <= MAX_ADAPTIVE_RULES:
        raise ValueError(f"max_rules must be between 0 and {MAX_ADAPTIVE_RULES}")
    vocab: list[bytes] = []
    token_to_id: dict[bytes, int] = {}
    seq: list[int] = []
    for token in tokens:
        idx = token_to_id.get(token)
        if idx is None:
            idx = len(vocab)
            if idx >= MAX_VOCAB:
                raise DrawingError("unique-token count exceeds limit")
            token_to_id[token] = idx
            vocab.append(token)
        seq.append(idx)

    rules: list[tuple[int, int]] = []
    for _ in range(max_rules):
        if len(seq) < 4:
            break
        counts = Counter(zip(seq, seq[1:]))
        if not counts:
            break
        candidates = [pair for pair, _ in counts.most_common(PAIR_CANDIDATES)]
        candidate_set = set(candidates)
        # Count non-overlapping occurrences for every shortlisted pair in one pass.
        non_overlap: Counter[tuple[int, int]] = Counter()
        next_allowed: dict[tuple[int, int], int] = {}
        for index in range(len(seq) - 1):
            pair = (seq[index], seq[index + 1])
            if pair in candidate_set and index >= next_allowed.get(pair, -1):
                non_overlap[pair] += 1
                next_allowed[pair] = index + 2

        new_symbol = len(vocab) + len(rules)
        new_cost = _varint_size(new_symbol)
        best_pair: tuple[int, int] | None = None
        best_score = 0
        for pair in candidates:
            occurrences = non_overlap[pair]
            if occurrences < 2:
                continue
            left, right = pair
            rule_cost = _varint_size(left) + _varint_size(right)
            score = occurrences * (rule_cost - new_cost) - rule_cost
            if score > best_score:
                best_score = score
                best_pair = pair
        if best_pair is None:
            break
        rules.append(best_pair)
        seq = _replace_pair(seq, best_pair, new_symbol)

    return vocab, rules, seq


def encode(raw: bytes, *, max_rules: int = MAX_RULES) -> bytes | None:
    """Return a reversible Drawing representation, or None if ineligible.

    Repeated surface atoms may be interned in the vocabulary. One-off atoms
    remain inline at the root so the dictionary does not pay for unique words.
    Grammar rules preserve the order of the original surface symbols.
    """
    if not 0 <= max_rules <= MAX_ADAPTIVE_RULES:
        raise ValueError(f"max_rules must be between 0 and {MAX_ADAPTIVE_RULES}")
    raw = bytes(raw)
    tokens = _tokenize(raw)
    if tokens is None:
        return None
    try:
        all_vocab, rules, root = _build_grammar(tokens, max_rules=max_rules)
    except DrawingError:
        return None

    token_to_internal = {token: idx for idx, token in enumerate(all_vocab)}
    token_freq = Counter(token_to_internal[token] for token in tokens)
    rule_terminals: set[int] = set()
    for left, right in rules:
        if left < len(all_vocab):
            rule_terminals.add(left)
        if right < len(all_vocab):
            rule_terminals.add(right)

    selected_internal: list[int] = []
    for idx, token in enumerate(all_vocab):
        freq = token_freq[idx]
        if freq < 2:
            continue
        inline_cost = freq * (_varint_size((len(token) << 1) | 1) + len(token))
        dict_id = len(selected_internal)
        dictionary_cost = _varint_size(len(token)) + len(token) + freq * _varint_size(dict_id << 1)
        if idx in rule_terminals or dictionary_cost < inline_cost:
            selected_internal.append(idx)

    if len(selected_internal) > MAX_VOCAB:
        return None
    internal_to_dictionary = {internal: idx for idx, internal in enumerate(selected_internal)}
    selected_vocab = [all_vocab[internal] for internal in selected_internal]
    all_terminal_count = len(all_vocab)
    dictionary_count = len(selected_vocab)

    def remap_symbol(symbol: int) -> int:
        if symbol < all_terminal_count:
            mapped = internal_to_dictionary.get(symbol)
            if mapped is None:
                raise DrawingError("grammar rule references a non-dictionary terminal")
            return mapped
        return dictionary_count + (symbol - all_terminal_count)

    format_version = ADAPTIVE_VERSION if len(rules) > MAX_RULES else VERSION
    out = bytearray(_HEADER.pack(
        MAGIC, format_version, 0, 0,
        len(raw), len(tokens), dictionary_count, len(rules), len(root),
        zlib.crc32(raw) & 0xFFFFFFFF,
    ))
    for token in selected_vocab:
        if len(token) > MAX_TOKEN_BYTES:
            return None
        _put_uvarint(len(token), out)
        out.extend(token)
    for left, right in rules:
        _put_uvarint(remap_symbol(left), out)
        _put_uvarint(remap_symbol(right), out)
    for symbol in root:
        if symbol < all_terminal_count:
            dictionary_id = internal_to_dictionary.get(symbol)
            if dictionary_id is None:
                token = all_vocab[symbol]
                _put_uvarint((len(token) << 1) | 1, out)
                out.extend(token)
            else:
                _put_uvarint(dictionary_id << 1, out)
        else:
            rule_id = dictionary_count + (symbol - all_terminal_count)
            _put_uvarint(rule_id << 1, out)
    return bytes(out)


def encode_adaptive(raw: bytes, *, max_rules: int = MAX_ADAPTIVE_RULES) -> tuple[bytes | None, dict]:
    """Try bounded grammar-rule budgets and keep the smallest complete DRW1 stream.

    The search is opt-in: encode() retains the stable v1 two-rule default.
    Ties prefer fewer rules, avoiding extra decoder work.
    """
    if not 0 <= max_rules <= MAX_ADAPTIVE_RULES:
        raise ValueError(f"max_rules must be between 0 and {MAX_ADAPTIVE_RULES}")
    candidates = []
    best_payload = None
    best_budget = 0
    best_rule_count = 0
    for budget in range(max_rules + 1):
        payload = encode(raw, max_rules=budget)
        if payload is None:
            return None, {"eligible": False, "reason": "input is not eligible for Drawing", "candidates": candidates}
        actual_rules = _HEADER.unpack_from(payload)[7]
        candidates.append({"rule_budget": budget, "rules_used": actual_rules, "encoded_bytes": len(payload)})
        if best_payload is None or len(payload) < len(best_payload):
            best_payload = payload
            best_budget = budget
            best_rule_count = actual_rules
    return best_payload, {
        "eligible": True,
        "search_max_rules": max_rules,
        "selected_rule_budget": best_budget,
        "selected_rule_count": best_rule_count,
        "selected_bytes": len(best_payload) if best_payload is not None else 0,
        "candidates": candidates,
    }


def decode(encoded: bytes, expected_size: int | None = None) -> bytes:
    """Expand a Drawing v1 grammar and return the exact original UTF-8 bytes."""
    encoded = bytes(encoded)
    if len(encoded) < _HEADER.size:
        raise DrawingError("truncated Drawing header")
    (magic, version, flags, reserved, raw_size, token_count, vocab_count,
     rule_count, root_count, crc32) = _HEADER.unpack_from(encoded)
    if magic != MAGIC or version not in (VERSION, ADAPTIVE_VERSION, DRAWING_V3_VERSION) or flags != 0 or reserved != 0:
        raise DrawingError("unsupported or invalid Drawing header")
    if raw_size > MAX_RAW_BYTES or token_count > MAX_TOKENS:
        raise DrawingError("declared Drawing output exceeds safety limit")
    if expected_size is not None and raw_size != expected_size:
        raise DrawingError("Drawing original-size mismatch")
    rule_limit = (MAX_RULES if version == VERSION else
                  MAX_ADAPTIVE_RULES if version == ADAPTIVE_VERSION else
                  MAX_DRAWING_V3_RULES)
    if vocab_count > MAX_VOCAB or rule_count > rule_limit or root_count > MAX_TOKENS:
        raise DrawingError("Drawing table count exceeds safety limit")
    if (token_count == 0) != (vocab_count == 0 and rule_count == 0 and root_count == 0):
        raise DrawingError("inconsistent empty Drawing stream")

    pos = _HEADER.size
    vocab: list[bytes] = []
    total_vocab_bytes = 0
    for _ in range(vocab_count):
        n, pos = _get_uvarint(encoded, pos, limit=MAX_TOKEN_BYTES)
        if n == 0 or pos + n > len(encoded):
            raise DrawingError("invalid or truncated Drawing token")
        token = encoded[pos:pos + n]
        pos += n
        try:
            token.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise DrawingError("Drawing token is not valid UTF-8") from exc
        total_vocab_bytes += n
        vocab.append(token)
    if total_vocab_bytes > raw_size:
        raise DrawingError("Drawing vocabulary exceeds original size")

    rules: list[tuple[int, int]] = []
    symbol_count = vocab_count
    expanded_bytes = [len(token) for token in vocab]
    expanded_tokens = [1] * vocab_count
    for _ in range(rule_count):
        left, pos = _get_uvarint(encoded, pos, limit=MAX_VOCAB + rule_limit)
        right, pos = _get_uvarint(encoded, pos, limit=MAX_VOCAB + rule_limit)
        if left >= symbol_count or right >= symbol_count:
            raise DrawingError("grammar rule has forward or invalid reference")
        byte_len = expanded_bytes[left] + expanded_bytes[right]
        atom_count = expanded_tokens[left] + expanded_tokens[right]
        if byte_len > raw_size or atom_count > token_count:
            raise DrawingError("grammar expansion exceeds declared output bounds")
        rules.append((left, right))
        expanded_bytes.append(byte_len)
        expanded_tokens.append(atom_count)
        symbol_count += 1

    root: list[tuple[int, bytes | None]] = []
    root_bytes = 0
    root_tokens = 0
    for _ in range(root_count):
        tagged, pos = _get_uvarint(encoded, pos, limit=max(MAX_TOKEN_BYTES * 2 + 1, (MAX_VOCAB + rule_limit) * 2))
        if tagged & 1:
            literal_len = tagged >> 1
            if literal_len == 0 or literal_len > MAX_TOKEN_BYTES or pos + literal_len > len(encoded):
                raise DrawingError("invalid or truncated inline root token")
            literal = encoded[pos:pos + literal_len]
            pos += literal_len
            try:
                literal.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise DrawingError("inline root token is not valid UTF-8") from exc
            root.append((-1, literal))
            root_bytes += literal_len
            root_tokens += 1
        else:
            symbol = tagged >> 1
            if symbol >= symbol_count:
                raise DrawingError("root contains invalid grammar reference")
            root.append((symbol, None))
            root_bytes += expanded_bytes[symbol]
            root_tokens += expanded_tokens[symbol]
        if root_bytes > raw_size or root_tokens > token_count:
            raise DrawingError("root expansion exceeds declared output bounds")

    if pos != len(encoded):
        raise DrawingError("trailing bytes after Drawing payload")
    if root_bytes != raw_size or root_tokens != token_count:
        raise DrawingError("Drawing expansion size/token-count mismatch")

    out = bytearray()
    for root_symbol, literal in root:
        if literal is not None:
            out.extend(literal)
            continue
        stack = [root_symbol]
        while stack:
            symbol = stack.pop()
            if symbol < vocab_count:
                out.extend(vocab[symbol])
            else:
                rule_idx = symbol - vocab_count
                if rule_idx >= len(rules):
                    raise DrawingError("invalid grammar node")
                if len(stack) > MAX_EXPANSION_DEPTH:
                    raise DrawingError("grammar expansion depth exceeds limit")
                left, right = rules[rule_idx]
                stack.append(right)
                stack.append(left)
            if len(out) > raw_size:
                raise DrawingError("decoded Drawing output exceeds declared size")
    if len(out) != raw_size or (zlib.crc32(out) & 0xFFFFFFFF) != crc32:
        raise DrawingError("Drawing output checksum/size mismatch")
    return bytes(out)


def inspect(raw: bytes) -> dict:
    """Return a lightweight structural map for diagnostics; it is not stored.

    LOCATIVE edges are intentionally conservative pattern hints ("di" or
    "Di" + whitespace + one word), not a full Indonesian NLP parse.
    """
    raw = bytes(raw)
    tokens = _tokenize(raw)
    if tokens is None:
        return {"eligible": False, "reason": "not valid UTF-8 text or over limit"}
    vocab, rules, root = _build_grammar(tokens)
    lexical_seen = set()
    for token in vocab:
        lexical_text = token.decode("utf-8").strip()
        if lexical_text.isalpha():
            lexical_seen.add(lexical_text)
    lexical = sorted(lexical_seen, key=lambda s: s.casefold())

    edges = []
    for i in range(len(tokens) - 1):
        prefix = tokens[i]
        target = tokens[i + 1]
        try:
            prefix_text = prefix.decode("utf-8")
            dest = target.decode("utf-8").strip()
        except UnicodeDecodeError:
            continue
        relation = re.fullmatch(r"(di|Di)\s+", prefix_text)
        if relation and dest.isalpha():
            edges.append({"type": "LOCATIVE", "surface": relation.group(1),
                          "target": dest, "token_index": i})
    return {
        "eligible": True,
        "original_bytes": len(raw),
        "surface_atom_count": len(tokens),
        "unique_surface_atoms": len(vocab),
        "unique_words": lexical,
        "grammar_nodes": [
            {"id": len(vocab) + i, "left": left, "right": right}
            for i, (left, right) in enumerate(rules)
        ],
        "root_symbol_count": len(root),
        "locative_edges": edges,
    }


__all__ = ["MAGIC", "VERSION", "ADAPTIVE_VERSION", "MAX_RULES", "MAX_ADAPTIVE_RULES", "DrawingError", "encode", "encode_adaptive", "decode", "inspect"]


def _encode_state_v3(
    raw: bytes,
    tokens: list[bytes],
    all_vocab: list[bytes],
    rules: list[tuple[int, int]],
    root: list[int],
) -> bytes | None:
    """Serialize one incremental grammar state using the complete DRW1 cost."""
    token_to_internal = {token: idx for idx, token in enumerate(all_vocab)}
    token_freq = Counter(token_to_internal[token] for token in tokens)
    rule_terminals: set[int] = set()
    for left, right in rules:
        if left < len(all_vocab):
            rule_terminals.add(left)
        if right < len(all_vocab):
            rule_terminals.add(right)

    selected_internal: list[int] = []
    for idx, token in enumerate(all_vocab):
        freq = token_freq[idx]
        if freq < 2:
            continue
        inline_cost = freq * (_varint_size((len(token) << 1) | 1) + len(token))
        dict_id = len(selected_internal)
        dictionary_cost = (
            _varint_size(len(token)) + len(token)
            + freq * _varint_size(dict_id << 1)
        )
        if idx in rule_terminals or dictionary_cost < inline_cost:
            selected_internal.append(idx)

    if len(selected_internal) > MAX_VOCAB:
        return None
    if any(len(all_vocab[idx]) > MAX_TOKEN_BYTES for idx in selected_internal):
        return None

    internal_to_dictionary = {
        internal: idx for idx, internal in enumerate(selected_internal)
    }
    selected_vocab = [all_vocab[internal] for internal in selected_internal]
    dictionary_count = len(selected_vocab)
    all_terminal_count = len(all_vocab)

    def remap_symbol(symbol: int) -> int:
        if symbol < all_terminal_count:
            mapped = internal_to_dictionary.get(symbol)
            if mapped is None:
                raise DrawingError("grammar rule references a non-dictionary terminal")
            return mapped
        return dictionary_count + (symbol - all_terminal_count)

    if len(rules) <= MAX_RULES:
        format_version = VERSION
    elif len(rules) <= MAX_ADAPTIVE_RULES:
        format_version = ADAPTIVE_VERSION
    else:
        format_version = DRAWING_V3_VERSION

    out = bytearray(_HEADER.pack(
        MAGIC, format_version, 0, 0,
        len(raw), len(tokens), dictionary_count, len(rules), len(root),
        zlib.crc32(raw) & 0xFFFFFFFF,
    ))
    for token in selected_vocab:
        _put_uvarint(len(token), out)
        out.extend(token)
    for left, right in rules:
        _put_uvarint(remap_symbol(left), out)
        _put_uvarint(remap_symbol(right), out)
    for symbol in root:
        if symbol < all_terminal_count:
            dictionary_id = internal_to_dictionary.get(symbol)
            if dictionary_id is None:
                token = all_vocab[symbol]
                _put_uvarint((len(token) << 1) | 1, out)
                out.extend(token)
            else:
                _put_uvarint(dictionary_id << 1, out)
        else:
            rule_id = dictionary_count + (symbol - all_terminal_count)
            _put_uvarint(rule_id << 1, out)
    return bytes(out)


def encode_adaptive_v2(
    raw: bytes,
    *,
    max_rules: int = MAX_DRAWING_V3_RULES,
) -> tuple[bytes | None, dict]:
    """Search up to 24 grammar rules with one tokenization and incremental search.

    Compared with encode_adaptive(), this wider search considers up to 256
    frequent adjacent-token pairs per rule, builds the token vocabulary only
    once, applies one selected pair at a time, and serializes every complete
    candidate state. DRW1 wire version 3 is used only above eight rules.
    """
    if not 0 <= max_rules <= MAX_DRAWING_V3_RULES:
        raise ValueError(
            f"max_rules must be between 0 and {MAX_DRAWING_V3_RULES}"
        )
    raw = bytes(raw)
    tokens = _tokenize(raw)
    if tokens is None:
        return None, {
            "eligible": False,
            "reason": "input is not eligible for Drawing",
            "candidates": [],
        }

    vocab: list[bytes] = []
    token_to_id: dict[bytes, int] = {}
    seq: list[int] = []
    for token in tokens:
        idx = token_to_id.get(token)
        if idx is None:
            idx = len(vocab)
            if idx >= MAX_VOCAB:
                return None, {
                    "eligible": False,
                    "reason": "unique-token count exceeds limit",
                    "candidates": [],
                }
            token_to_id[token] = idx
            vocab.append(token)
        seq.append(idx)

    rules: list[tuple[int, int]] = []
    candidates_report: list[dict] = []
    best_payload: bytes | None = None
    best_budget = 0
    best_rule_count = 0

    for budget in range(max_rules + 1):
        payload = _encode_state_v3(raw, tokens, vocab, rules, seq)
        if payload is None:
            return None, {
                "eligible": False,
                "reason": "grammar state exceeds Drawing limits",
                "candidates": candidates_report,
            }
        candidates_report.append({
            "rule_budget": budget,
            "rules_used": len(rules),
            "format_version": _HEADER.unpack_from(payload)[1],
            "encoded_bytes": len(payload),
        })
        if best_payload is None or len(payload) < len(best_payload):
            best_payload = payload
            best_budget = budget
            best_rule_count = len(rules)

        if budget == max_rules or len(seq) < 4:
            break

        pair_counts = Counter(zip(seq, seq[1:]))
        shortlisted = pair_counts.most_common(PAIR_CANDIDATES_V3)
        if not shortlisted:
            break
        candidate_set = {pair for pair, _ in shortlisted}

        non_overlap: Counter[tuple[int, int]] = Counter()
        next_allowed: dict[tuple[int, int], int] = {}
        for index in range(len(seq) - 1):
            pair = (seq[index], seq[index + 1])
            if pair in candidate_set and index >= next_allowed.get(pair, -1):
                non_overlap[pair] += 1
                next_allowed[pair] = index + 2

        new_symbol = len(vocab) + len(rules)
        new_cost = _varint_size(new_symbol)
        best_pair: tuple[int, int] | None = None
        best_score = 0
        for pair, _overlapping_count in shortlisted:
            occurrences = non_overlap[pair]
            if occurrences < 2:
                continue
            left, right = pair
            rule_cost = _varint_size(left) + _varint_size(right)
            score = occurrences * (rule_cost - new_cost) - rule_cost
            if score > best_score:
                best_score = score
                best_pair = pair
        if best_pair is None:
            break

        rules.append(best_pair)
        seq = _replace_pair(seq, best_pair, new_symbol)

    return best_payload, {
        "eligible": True,
        "search_max_rules": max_rules,
        "candidate_pair_limit": PAIR_CANDIDATES_V3,
        "tokenized_once": True,
        "incremental_grammar_search": True,
        "selected_rule_budget": best_budget,
        "selected_rule_count": best_rule_count,
        "selected_format_version": (
            _HEADER.unpack_from(best_payload)[1] if best_payload is not None else 0
        ),
        "selected_bytes": len(best_payload) if best_payload is not None else 0,
        "candidates": candidates_report,
    }

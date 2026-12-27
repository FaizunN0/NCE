# NCE engine API contract v1.4.x

This file describes the boundary shared by CLI, TUI, future GUI, and platform ports.

## Ownership

- UI owns prompts, navigation, progress display, and confirmation.
- Engine owns archive parsing/writing, codec dispatch, object identity, dedup, checksums, and safety bounds.
- Codec modules own transform/encode/decode and must not write archive files directly.

## Stable operation surface

| User intent | API owner | Primary operation |
|---|---|---|
| Create archive | `NCEWriter` | `add_file`, `add_bytes`, `finalize` |
| Read catalogue | `NCEReader` | `list_objects` |
| Verify | `NCEReader` | `verify` |
| Extract object | `NCEReader` | `extract_object` |
| Partial byte read | `NCEReader` | `read_range` |
| Add object | `NCEArchiveEditor` | `add_file` |
| Replace object | `NCEArchiveEditor` | `replace_file` |
| Remove object | `NCEArchiveEditor` | `delete_object` |
| Change metadata | `NCEArchiveEditor` | `update_metadata` |
| Reclaim obsolete records | `NCEArchiveEditor` | `compact` |

## Required identity and integrity behavior

- Object ID remains stable across content replacement unless an explicit new object is created.
- Content hash identifies bytes, not the logical object.
- Metadata must preserve source/provenance/license fields when provided.
- Per-chunk and object-level integrity checks are mandatory.
- Any decompressed size must equal the declared size exactly.

## Codec interface

A codec candidate receives one bounded chunk and returns an encoded payload or declines. Candidate selection is based on actual stored byte length, including transform headers. The raw codec remains the safe fallback. Decoders validate lengths and bounds before producing output.

The v1.4.1 native LZSS path is bitstream-compatible with the v1.3 Python reference; it is an acceleration implementation, not a new archive codec ID.

## Native runtime acceleration

The v1.4.1 native LZSS path is bitstream-compatible with the v1.3 Python reference. The v1.4.2 native NWD1 decoder accelerates the intermediate expansion stage inside NCB1 only. Both are implementation backends: they do not add codec IDs or change the archive format. Keep the Python reference implementations available as fallback paths when native compilation or loading is unavailable. A native decoder rejection of malformed input must not be silently retried with a more permissive decoder.

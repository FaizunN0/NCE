# NCE Engine API Contract v1.4

The CLI/TUI own user interaction. The core engine owns archive parsing/writing, codec selection, identity, deduplication and integrity. Codec modules own bounded chunk transforms and do not write archive files directly.

Stable operations:
- Create: `NCEWriter.add_file()`, `add_bytes()`, `finalize()`
- Read: `NCEReader.list_objects()`, `read_object()`, `read_range()`, `verify()`, `extract_object()`
- Edit: `NCEArchiveEditor.add_file()`, `replace_file()`, `delete_object()`, `update_metadata()`, `compact()`

Object IDs represent logical objects; content hashes represent exact bytes. Replacing object content should preserve object identity unless the caller explicitly creates a new object. Decoders must validate declared lengths and reject malformed/truncated payloads. Raw storage remains the safe fallback when a candidate does not reduce actual stored bytes.

Native accelerators are optional. Python reference implementations remain available for portability and correctness comparisons. Native failure to compile/load should select fallback; malformed compressed data must still be rejected by the decoder.

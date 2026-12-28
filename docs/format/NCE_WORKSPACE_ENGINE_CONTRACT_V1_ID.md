# NCE Workspace Engine Contract — v0 experiment / v1 direction

**Status:** an experimental v0 implementation exists in `nce/experiments/workspace_v0.py`. It is a logical directory layer inside the existing NCE object archive, not a new binary container format. The manifest schema is experimental and not a stable release contract.

## 1. Intent

NCE Workspace is an archive experience similar to ZIP: one archive contains one file or a complete root directory tree, can be listed and verified, and can restore the original paths and bytes.

It is not a ZIP file or a ZIP wrapper. The archive bytes and compression objects are stored by the existing NCE engine. A Workspace-aware reader interprets the Workspace manifest and maps object IDs back to file paths.

Generic ZIP tools cannot read NCE. A generic NCE object reader may inspect the underlying NCE objects, but it does not automatically know the Workspace tree semantics.

## 2. Current v0 representation

The current implementation reuses the existing NCE archive container and APIs:

- `NCEWriter(archive_path, chunk_size=65536, workers=1, codec_backend='auto')`
- `NCEWriter.add_file(source, name=None, object_id=None, metadata=None)`
- `NCEWriter.add_bytes(data, name, object_id=None, metadata=None)`
- `NCEWriter.finalize()`
- `NCEReader(archive_path, codec_backend='auto')`
- `NCEReader.list_objects()`
- `NCEReader.read_object(object_id)`
- `NCEReader.read_range(object_id, start, length)`
- `NCEReader.verify()`
- `NCEReader.extract_object(object_id, destination)`

The Workspace v0 layer adds:

- one manifest object with the fixed 32-character lowercase hex object ID `4e4345574f524b53504143454d414e31`;
- logical name `NCE_WORKSPACE_MANIFEST_V0`;
- JSON fields `magic='NCEW'`, `version=0`, root type/name, and entries;
- directory entries containing normalized relative path;
- file entries containing relative path, NCE object ID, original size, and SHA-256;
- one NCE object per file, added through `NCEWriter.add_file()`.

File objects use the engine-generated UUID object IDs. The manifest's object ID follows the same 32-hex UUID contract. The underlying NCE archive remains responsible for its header, chunk table, compression, and storage details.

## 3. Workspace-aware reader API

The experimental API is:

- `pack(source, archive_path, chunk_size=..., workers=..., codec_backend=..., overwrite=False)`
- `WorkspaceReader(archive_path, codec_backend='auto')`
- `reader.root`
- `reader.list_entries()`
- `reader.verify()`
- `reader.extract_file(relative_path, destination, overwrite=False)`
- `reader.unpack(destination, overwrite=False)`

These APIs are currently in `nce.experiments.workspace_v0`; they are not yet exposed from `nce` or connected to the main CLI/TUI. A standalone experimental command frontend is available with `python -m nce.experiments.workspace_cli_v0` (pack/list/verify/unpack/extract).

The reader first inspects the NCE object index and rejects a missing, duplicated, invalid-sized, or over-16-MiB manifest before calling `read_object()`. It then validates manifest structure, entry count, safe relative paths, object IDs, file lengths, and SHA-256. Verification reads file objects through bounded `read_range()` calls. Extraction writes to a temporary path and checks the reconstructed file before final placement.

## 4. Safety and v0 limits

The initial implementation:

- supports regular files and directories;
- preserves empty directories;
- preserves byte-for-byte file content;
- rejects symlinks and non-regular entries;
- rejects absolute paths, drive prefixes, parent traversal, ambiguous backslashes, and path collisions after normalization;
- does not overwrite an existing archive or output file unless explicitly requested;
- uses a manifest size limit of 16 MiB and a maximum entry count;
- does not preserve permissions, timestamps, hardlinks, symlink targets, sparse extents, alternate streams, or extended attributes.

The current `unpack(overwrite=True)` permits merging into the selected root; it does not delete unrelated files already present there. More extensive extraction policy is needed before release.

## 5. Proprietary format versus security

The need for the NCE engine is a compatibility and tooling boundary, not encryption. If format details or engine source are available, another implementation may be written. Do not describe an uncommon file extension, custom codec, or private reader as a cryptographic secret.

If confidentiality is needed, add authenticated encryption as a separate layer with user-managed keys and recovery rules. Compression and encryption solve different problems.

## 6. Future compatibility contract

Before v1 becomes stable:

1. freeze the manifest encoding, versioning rules, and reserved object-ID namespace;
2. define how a Workspace-aware reader handles unknown optional/required manifest fields;
3. add cross-version fixtures and define minimum reader versions;
4. guarantee deterministic ordering and path normalization across supported OSes;
5. test truncated archives, corrupt manifests, invalid object IDs, path traversal, symlink races, disk-full failures, and interrupted writes;
6. measure peak RSS and throughput with large file trees;
7. decide metadata-preservation and overwrite policies;
8. expose list/verify/extract/unpack consistently through CLI, TUI, and public Python API.

Do not reassign existing NCE codec IDs 0–5. Any future transform or codec must have an explicit decoder identity and compatibility test before being used in Workspace archives.

## 7. Multimodal boundary

The Workspace manifest may later identify typed payload objects such as text, image, audio, or video. This is only a future extension point. v0 treats files as opaque byte streams and focuses on exact file/directory restoration. Do not add modality-specific transforms until text archives, directory safety, and cross-version recovery are stable.

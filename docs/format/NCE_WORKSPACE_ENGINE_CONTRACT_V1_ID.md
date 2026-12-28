# NCE Workspace Engine Contract v1 (proposal)

**Status:** proposal only. No archive writer/reader or file magic is implemented by this document.

## 1. Intent

NCE Workspace is a native archive/container format, not a ZIP wrapper. One archive file may contain one file or a complete root directory tree. The end user interacts with it like an archive: pack, open/list, verify, extract, and unpack.

The archive is not self-executing. A compatible NCE engine is required to parse its manifest, interpret codec/transform IDs, decode chunks, and restore original paths and file bytes.

## 2. Engine contract

The same engine must expose a small stable API to CLI, TUI/GUI, and third-party applications:

- `open_archive(path) -> ArchiveReader`
- `reader.list_entries() -> iterable[EntryInfo]`
- `reader.verify(mode='full'|'metadata') -> VerifyReport`
- `reader.open_file(relative_path) -> BinaryIO`
- `reader.extract_file(relative_path, destination, overwrite=False)`
- `reader.unpack(destination, overwrite=False)`
- `pack_file(source, output, options) -> PackReport`
- `pack_directory(root, output, options) -> PackReport`

Exact names and object models are not frozen yet. The contract requires streaming reads/writes, clear errors, and deterministic reports.

## 3. Compatibility model

An archive declares a container version and required feature flags. Each chunk declares its codec ID, transform ID/version, parameters, original size, encoded size, and integrity metadata.

The engine maintains an explicit registry. If it encounters an unsupported required feature or transform, it stops with a clear compatibility error. It must never guess a decoder based on payload bytes. Codec IDs 0–5 already defined by NCE remain reserved and cannot be reassigned.

Engine versions may support multiple archive generations. A future writer must be able to select a compatibility profile if users need archives readable by older engines.

## 4. Proprietary format versus security

A custom format prevents generic ZIP-only tools from understanding the archive by accident. It also allows NCE to evolve its own indexes and codecs.

That property is not encryption. If the format specification or engine implementation can be inspected, another implementation can potentially be written. If confidentiality is required, add authenticated encryption as an independent layer with user-managed keys and explicit recovery rules. Do not describe codec secrecy or a private file extension as cryptographic protection.

## 5. Container layout proposal

The physical layout is not yet frozen. Candidate structure:

    [fixed header]
    [versioned manifest]
    [chunk index]
    [chunk payload stream]
    [footer/index locator]

The final spec must define byte order, integer widths, offset semantics, alignment, checksums, size limits, required/optional feature bits, and forward/backward compatibility rules.

The manifest contains normalized relative paths and entry metadata. Chunk indexes reference content hashes and payload extents. Multiple file entries may refer to one stored chunk for exact-byte deduplication.

## 6. Integrity and safety

At minimum:

- SHA-256 over each reconstructed file and each unique chunk, with stored lengths;
- metadata/header checksums for early corruption detection;
- strict overflow-safe bounds for offsets, lengths, and counts;
- safe path normalization and root containment on extraction;
- no silent overwrite;
- temporary output followed by verification and atomic rename;
- resource limits for decompression expansion, manifest sizes, workers, and queued chunks.

Integrity hashes detect corruption; they do not authenticate who created an archive. Authenticated encryption or signatures are separate future features.

## 7. Versioning gates

Do not freeze or publish the binary format until:

1. text codecs and transform IDs have stable decoder contracts;
2. every required transform has cross-version fixtures;
3. file and directory pack/unpack tests pass byte-identical checks;
4. interrupted writes, truncated files, malicious paths, invalid indexes, and corrupted payloads are tested;
5. streaming RSS and random-access costs are measured on large archives;
6. an old-reader compatibility policy is defined.

Multimodal types are intentionally excluded from v1. The container can reserve an extensible payload-type field, but the first implementation should support regular text/binary file bytes and directory metadata only.
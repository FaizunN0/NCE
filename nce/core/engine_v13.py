"""Load the compressed v1.3 engine source using only Python's standard library."""
import base64 as _base64
import lzma as _lzma
from pathlib import Path as _Path

_root = _Path(__file__).resolve().parent
_names = tuple(f"engine_v13.part{i:02d}.xz.b64" for i in range(13))
_payload = b"".join(_base64.b64decode((_root / name).read_bytes()) for name in _names)
_source = _lzma.decompress(_payload)
exec(compile(_source, str(_Path(__file__)), "exec"), globals())

# Replace the legacy candidate list worker with the memory-bounded selector.
# Keep a private reference for isolated before/after memory benchmarks.
_compress_chunk_worker_legacy = _compress_chunk_worker
from nce.experiments.hybrid_worker_v2 import compress_chunk_worker_v2 as _compress_chunk_worker


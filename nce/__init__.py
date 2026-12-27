"""Neuralese Compression Engine public Python API."""

__version__ = "1.4.3-alpha.1"

from .core.engine_v13 import (
    NCEArchiveEditor,
    NCEError,
    NCEReader,
    NCEWriter,
    IntegrityError,
)

__all__ = [
    "__version__", "NCEWriter", "NCEReader", "NCEArchiveEditor",
    "NCEError", "IntegrityError",
]

"""Backward-compatible import shim for :mod:`nce.native.worddict_native_v13`."""
import importlib as _importlib
import sys as _sys
_impl = _importlib.import_module("nce.native.worddict_native_v13")
if __name__ == "__main__":
    raise SystemExit("This module is a compatibility import shim; use the documented NCE launcher.")
else:
    _sys.modules[__name__] = _impl

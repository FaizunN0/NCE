"""Backward-compatible import shim for :mod:`nce.core.engine_v05_reference`."""
import importlib as _importlib
import sys as _sys
_impl = _importlib.import_module("nce.core.engine_v05_reference")
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    _sys.modules[__name__] = _impl

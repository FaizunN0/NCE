"""Backward-compatible import shim for :mod:`nce.interfaces.tui_v14`."""
import importlib as _importlib
import sys as _sys
_impl = _importlib.import_module("nce.interfaces.tui_v14")
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    _sys.modules[__name__] = _impl

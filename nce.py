#!/usr/bin/env python3
"""NCE v1.4.3-alpha user entry point. Standard library only."""
from nce_edition import apply_edition_environment

apply_edition_environment()

from nce_tui_v14 import main

if __name__ == "__main__":
    raise SystemExit(main())

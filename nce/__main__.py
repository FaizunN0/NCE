"""Run NCE with ``python -m nce``."""
from nce_edition import apply_edition_environment
apply_edition_environment()
from nce_tui_v14 import main
raise SystemExit(main())

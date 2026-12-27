#!/usr/bin/env python3
"""Edition metadata loader for NCE portable distributions."""
from __future__ import annotations

import json
import os
from pathlib import Path

VALID_PROFILES = {"low-memory", "balanced", "maximum-ratio", "swarm"}


def load_edition(path: Path | None = None) -> dict:
    config_path = path or Path(__file__).resolve().parents[2] / "nce_edition.json"
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"edition_id": "balanced", "display_name": "NCE Balanced Edition",
                "version": "1.4.3-alpha.1", "default_profile": "balanced"}
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read NCE edition metadata {config_path}: {exc}") from exc
    profile = data.get("default_profile", "balanced")
    if profile not in VALID_PROFILES:
        raise RuntimeError(f"Unsupported default profile in {config_path}: {profile!r}")
    return data


def apply_edition_environment(path: Path | None = None) -> dict:
    """Set package defaults without overriding explicit user environment choices."""
    edition = load_edition(path)
    os.environ.setdefault("NCE_DEFAULT_PROFILE", edition.get("default_profile", "balanced"))
    os.environ.setdefault("NCE_EDITION_NAME", edition.get("display_name", "NCE Balanced Edition"))
    return edition

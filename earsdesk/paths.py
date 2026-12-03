"""Locate bundled resources in a source run and in a packaged build."""
from __future__ import annotations

import sys
from pathlib import Path


def app_root() -> Path:
    """Folder that contains ``assets`` and ``presets``."""
    if getattr(sys, "frozen", False):
        # PyInstaller unpacks data files into _MEIPASS (onefile) or _internal.
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def resource(*parts: str) -> Path:
    return app_root().joinpath(*parts)

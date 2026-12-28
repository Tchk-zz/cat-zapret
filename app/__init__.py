"""Zapret GUI application package."""

from __future__ import annotations

import sys
from pathlib import Path

_FALLBACK_VERSION = "0.0.0"


def read_version() -> str:
    """Read the running build's VERSION, or return an empty string."""
    candidates = []
    if getattr(sys, "frozen", False):
        bundled_dir = getattr(sys, "_MEIPASS", "")
        if bundled_dir:
            candidates.append(Path(bundled_dir) / "VERSION")
        candidates.append(Path(sys.executable).resolve().parent / "VERSION")
    else:
        candidates.append(Path(__file__).resolve().parent.parent / "VERSION")

    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            continue
        if text:
            return text
    return ""


__version__ = read_version() or _FALLBACK_VERSION

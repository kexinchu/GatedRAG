from __future__ import annotations

from typing import Any


def clean_content(value: Any) -> str:
    if isinstance(value, str):
        return value
    return str(value or "")


def normalize_transport_text(value: Any) -> str:
    """Undo byte-level display markers leaked by some local tool parsers."""
    return clean_content(value).replace("Ġ", " ").replace("Ċ", "\n")

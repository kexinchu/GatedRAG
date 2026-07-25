from __future__ import annotations

import json
import re
from typing import Any


def extract_json(text: str) -> Any:
    text = normalize_model_text(text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        candidate = fenced.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    starts = [idx for idx in [text.find("{"), text.find("[")] if idx >= 0]
    if not starts:
        raise ValueError("No JSON object or array found")
    start = min(starts)
    end_chars = ["}", "]"]
    ends = [text.rfind(ch) for ch in end_chars if text.rfind(ch) >= start]
    if not ends:
        raise ValueError("No JSON terminator found")
    end = max(ends)
    return json.loads(text[start : end + 1])


def normalize_model_text(text: str) -> str:
    return (
        text.replace("\u0120", " ")
        .replace("\u010a", "\n")
        .replace("\u0121", "g")
        .replace("\u0122", "G")
    )

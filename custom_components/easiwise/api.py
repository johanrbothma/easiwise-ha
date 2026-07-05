"""Client for the EasiWise geyser local HTTP API."""
from __future__ import annotations

from typing import Any

from .const import STRING_FIELDS


def _coerce(raw: dict[str, str]) -> dict[str, Any]:
    """Cast numeric string values to int; keep STRING_FIELDS and non-numeric as-is."""
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key in STRING_FIELDS:
            out[key] = value
            continue
        try:
            out[key] = int(value)
        except (TypeError, ValueError):
            out[key] = value
    return out

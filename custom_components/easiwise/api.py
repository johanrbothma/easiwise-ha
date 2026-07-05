"""Client for the EasiWise geyser local HTTP API."""
from __future__ import annotations

from typing import Any

import aiohttp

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


class EasiWiseClient:
    """Thin async wrapper over the geyser's HTTP endpoints."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self._session = session
        self._base = f"http://{host}"

    async def _get(self, path: str) -> dict[str, Any]:
        async with self._session.get(f"{self._base}{path}") as resp:
            resp.raise_for_status()
            # Embedded server may send a wrong/missing content-type.
            return _coerce(await resp.json(content_type=None))

    async def _post(self, path: str, params: dict[str, int] | None = None) -> None:
        async with self._session.post(f"{self._base}{path}", params=params) as resp:
            resp.raise_for_status()

    async def async_get_index(self) -> dict[str, Any]:
        return await self._get("/index")

    async def async_get_timer(self) -> dict[str, Any]:
        return await self._get("/timer")

    async def async_get_energy(self) -> dict[str, Any]:
        return await self._get("/energy")

    async def async_set_temp(self, temp: int) -> None:
        await self._post("/settemp", {"GBT": temp})

    async def async_toggle_boost(self) -> None:
        await self._post("/boost")

    async def async_toggle_holiday(self) -> None:
        await self._post("/holiday")

    async def async_set_ado(self, on: bool) -> None:
        await self._post("/save", {"ado": 1 if on else 0})

    async def async_set_tariff(self, cents: int) -> None:
        await self._post("/save", {"tar": cents})

    async def async_set_timer_times(self, params: dict[str, int]) -> None:
        await self._post("/settimer", params)

    async def async_set_timer_temps(self, params: dict[str, int]) -> None:
        await self._post("/settimer", params)

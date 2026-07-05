"""DataUpdateCoordinator for EasiWise."""
from __future__ import annotations

import logging
from datetime import time, timedelta
from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EasiWiseClient
from .const import DOMAIN, MAX_TEMP, MIN_TEMP, POST_WRITE_DELAY, SLOW_POLL_EVERY

_LOGGER = logging.getLogger(__name__)


class EasiwiseDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the geyser and centralises writes."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: EasiWiseClient,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
            config_entry=entry,
        )
        self.client = client
        self._poll_count = 0
        self._timer: dict[str, Any] = {}
        self._energy: dict[str, Any] = {}
        self._refresh_unsub = None

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            index = await self.client.async_get_index()
            if self._poll_count % SLOW_POLL_EVERY == 0:
                self._timer = await self.client.async_get_timer()
                self._energy = await self.client.async_get_energy()
        except ClientError as err:
            raise UpdateFailed(f"Error communicating with EasiWise: {err}") from err
        self._poll_count += 1
        return {"index": index, "timer": self._timer, "energy": self._energy}

    def _schedule_refresh(self) -> None:
        """Re-poll after a short delay (writes return no state; effects lag one cycle).

        Cancellable + tracked so tests (and unload) don't leave a lingering timer.
        """
        if self._refresh_unsub is not None:
            self._refresh_unsub()
        self._refresh_unsub = async_call_later(
            self.hass, POST_WRITE_DELAY, self._async_delayed_refresh
        )

    async def _async_delayed_refresh(self, _now) -> None:
        self._refresh_unsub = None
        await self.async_request_refresh()

    def cancel_pending_refresh(self) -> None:
        """Cancel a scheduled post-write refresh, if any."""
        if self._refresh_unsub is not None:
            self._refresh_unsub()
            self._refresh_unsub = None

    # --- write actions -----------------------------------------------------

    async def async_set_temp(self, temp: int) -> None:
        if not (MIN_TEMP <= temp <= MAX_TEMP):
            raise HomeAssistantError(f"Temperature {temp} out of range {MIN_TEMP}-{MAX_TEMP}")
        await self.client.async_set_temp(temp)
        self._schedule_refresh()

    async def async_set_boost(self, on: bool) -> None:
        if bool(self.data["index"]["Bst"]) != on:
            await self.client.async_toggle_boost()
        self._schedule_refresh()

    async def async_set_holiday(self, on: bool) -> None:
        if bool(self.data["index"]["Hol"]) != on:
            await self.client.async_toggle_holiday()
        self._schedule_refresh()

    async def async_set_ado(self, on: bool) -> None:
        await self.client.async_set_ado(on)
        self._schedule_refresh()

    async def async_set_tariff_rand(self, rand: float) -> None:
        await self.client.async_set_tariff(round(rand * 100))
        self._schedule_refresh()

    async def async_set_slot_temp(self, slot: int, temp: int) -> None:
        if not (MIN_TEMP <= temp <= MAX_TEMP):
            raise HomeAssistantError(f"Temperature {temp} out of range {MIN_TEMP}-{MAX_TEMP}")
        current = dict(self.data["timer"])
        current[f"T{slot}t"] = temp
        params = {f"T{s}t": current[f"T{s}t"] for s in (1, 2, 3, 4)}
        await self.client.async_set_timer_temps(params)
        self._schedule_refresh()

    async def async_set_slot_time(
        self, slot: int, *, on: time | None = None, off: time | None = None
    ) -> None:
        current = dict(self.data["timer"])
        if on is not None:
            current[f"T{slot}hn"], current[f"T{slot}mn"] = on.hour, on.minute
        if off is not None:
            current[f"T{slot}hf"], current[f"T{slot}mf"] = off.hour, off.minute
        on_min = current[f"T{slot}hn"] * 60 + current[f"T{slot}mn"]
        off_min = current[f"T{slot}hf"] * 60 + current[f"T{slot}mf"]
        if off_min <= on_min:
            raise HomeAssistantError("Timer off-time must be after on-time")
        params = {
            f"T{s}{field}": current[f"T{s}{field}"]
            for s in (1, 2, 3, 4)
            for field in ("hn", "mn", "hf", "mf")
        }
        await self.client.async_set_timer_times(params)
        self._schedule_refresh()

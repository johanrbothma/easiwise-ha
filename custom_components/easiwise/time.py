"""Time platform for EasiWise (per-slot on/off times)."""
from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity


class EasiwiseSlotTime(EasiwiseEntity, TimeEntity):
    """A timer slot on- or off-time."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, slot: int, edge: str) -> None:
        super().__init__(coordinator)
        self._slot = slot
        self._edge = edge  # "on" or "off"
        self._hkey = f"T{slot}{'hn' if edge == 'on' else 'hf'}"
        self._mkey = f"T{slot}{'mn' if edge == 'on' else 'mf'}"
        self._attr_name = f"Slot {slot} {edge}"
        self._attr_unique_id = f"{self._ssid}_slot{slot}_{edge}"

    @property
    def native_value(self) -> time:
        return time(self._timer[self._hkey], self._timer[self._mkey])

    async def async_set_value(self, value: time) -> None:
        if self._edge == "on":
            await self.coordinator.async_set_slot_time(self._slot, on=value)
        else:
            await self.coordinator.async_set_slot_time(self._slot, off=value)


def async_get_times(coordinator: EasiwiseDataUpdateCoordinator) -> list[TimeEntity]:
    return [
        EasiwiseSlotTime(coordinator, slot, edge)
        for slot in (1, 2, 3, 4)
        for edge in ("on", "off")
    ]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_times(coordinator))

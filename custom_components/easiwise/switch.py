"""Switch platform for EasiWise."""
from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity


class EasiwiseSwitch(EasiwiseEntity, SwitchEntity):
    """A geyser boolean control."""

    def __init__(
        self,
        coordinator: EasiwiseDataUpdateCoordinator,
        *,
        key: str,
        name: str,
        field: str,
        setter: Callable[[bool], Coroutine[Any, Any, None]],
    ) -> None:
        super().__init__(coordinator)
        self._field = field
        self._setter = setter
        self._attr_name = name
        self._attr_unique_id = f"{self._ssid}_{key}"

    @property
    def is_on(self) -> bool:
        return bool(self._index[self._field])

    async def async_turn_on(self, **kwargs) -> None:
        await self._setter(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._setter(False)


def async_get_switches(
    coordinator: EasiwiseDataUpdateCoordinator,
) -> list[EasiwiseSwitch]:
    return [
        EasiwiseSwitch(
            coordinator, key="boost", name="Boost", field="Bst",
            setter=coordinator.async_set_boost,
        ),
        EasiwiseSwitch(
            coordinator, key="holiday", name="Holiday", field="Hol",
            setter=coordinator.async_set_holiday,
        ),
        EasiwiseSwitch(
            coordinator, key="ado", name="Auto drop-out", field="ADO",
            setter=coordinator.async_set_ado,
        ),
    ]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_switches(coordinator))

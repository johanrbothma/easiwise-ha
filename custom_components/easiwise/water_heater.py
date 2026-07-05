"""Water heater platform for EasiWise."""
from __future__ import annotations

from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .entity import EasiwiseEntity

MODE_NORMAL = "normal"
MODE_BOOST = "boost"


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EasiwiseWaterHeater(coordinator)])


class EasiwiseWaterHeater(EasiwiseEntity, WaterHeaterEntity):
    """Unified geyser control."""

    _attr_name = None  # use the device name
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_operation_list = [MODE_NORMAL, MODE_BOOST]
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.AWAY_MODE
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_water_heater"

    @property
    def current_temperature(self) -> float:
        return self._index["GT"]

    @property
    def target_temperature(self) -> float:
        return self._index["GBT"]

    @property
    def current_operation(self) -> str:
        return MODE_BOOST if self._index["Bst"] else MODE_NORMAL

    @property
    def is_away_mode_on(self) -> bool:
        return bool(self._index["Hol"])

    async def async_set_temperature(self, **kwargs) -> None:
        await self.coordinator.async_set_temp(int(kwargs[ATTR_TEMPERATURE]))

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        await self.coordinator.async_set_boost(operation_mode == MODE_BOOST)

    async def async_turn_away_mode_on(self) -> None:
        await self.coordinator.async_set_holiday(True)

    async def async_turn_away_mode_off(self) -> None:
        await self.coordinator.async_set_holiday(False)

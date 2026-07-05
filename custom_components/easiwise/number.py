"""Number platform for EasiWise (tariff + per-slot target temps)."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity


class EasiwiseTariff(EasiwiseEntity, NumberEntity):
    """Electricity tariff in R/kWh (stored on device in cents)."""

    _attr_name = "Tariff"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = "R/kWh"
    _attr_native_min_value = 0
    _attr_native_max_value = 20
    _attr_native_step = 0.01
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_tariff"

    @property
    def native_value(self) -> float:
        return self._energy["TA"] / 100

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_tariff_rand(value)


class EasiwiseSlotTemp(EasiwiseEntity, NumberEntity):
    """Target temperature for a timer slot."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_TEMP
    _attr_native_max_value = MAX_TEMP
    _attr_native_step = 1

    def __init__(self, coordinator, slot: int) -> None:
        super().__init__(coordinator)
        self._slot = slot
        self._attr_name = f"Slot {slot} temperature"
        self._attr_unique_id = f"{self._ssid}_slot{slot}_temp"

    @property
    def native_value(self) -> int:
        return self._timer[f"T{self._slot}t"]

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_slot_temp(self._slot, int(value))


def async_get_numbers(coordinator: EasiwiseDataUpdateCoordinator) -> list[NumberEntity]:
    entities: list[NumberEntity] = [EasiwiseTariff(coordinator)]
    entities += [EasiwiseSlotTemp(coordinator, s) for s in (1, 2, 3, 4)]
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_numbers(coordinator))

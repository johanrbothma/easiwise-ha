"""Sensor platform for EasiWise."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity

# Never-changed / unknown fields, surfaced for reverse-engineering. Off by default.
DIAG_FIELDS = ("Vem", "UPD", "PV", "ST", "Hst", "Hed", "Vel")


class EasiwiseTemperature(EasiwiseEntity, SensorEntity):
    _attr_name = "Temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_temperature"

    @property
    def native_value(self) -> int:
        return self._index["GT"]


class EasiwiseEnergyToday(EasiwiseEntity, SensorEntity):
    """Today's kWh. NOTE: D-index-for-today is unconfirmed (assumed D1)."""

    _attr_name = "Energy today"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_energy_today"

    @property
    def native_value(self) -> int:
        return self._energy["D1"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"daily": [self._energy[f"D{n}"] for n in range(1, 32)]}


class EasiwiseDiagSensor(EasiwiseEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, field: str) -> None:
        super().__init__(coordinator)
        self._field = field
        self._attr_name = field
        self._attr_unique_id = f"{self._ssid}_diag_{field}"

    @property
    def native_value(self) -> Any:
        return self._index.get(self._field)


def async_get_sensors(coordinator: EasiwiseDataUpdateCoordinator) -> list[SensorEntity]:
    entities: list[SensorEntity] = [
        EasiwiseTemperature(coordinator),
        EasiwiseEnergyToday(coordinator),
    ]
    entities += [EasiwiseDiagSensor(coordinator, f) for f in DIAG_FIELDS]
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_sensors(coordinator))

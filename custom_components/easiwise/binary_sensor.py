"""Binary sensor platform for EasiWise."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity

# Guessed fault flags (see notes §5). Diagnostic, off by default.
FAULT_FIELDS = {
    "WLE": "Water leak",
    "WVS": "Water valve",
    "GTE": "Geyser temp sensor",
    "EME": "Element",
    "OTE": "Over-temperature",
    "SPE": "Solar panel",
    "S1E": "Sensor 1",
    "S2E": "Sensor 2",
    "SEE": "Solar element enabled",
}


class EasiwiseHeating(EasiwiseEntity, BinarySensorEntity):
    _attr_name = "Heating"
    _attr_device_class = BinarySensorDeviceClass.HEAT

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_heating"

    @property
    def is_on(self) -> bool:
        return bool(self._index["GON"])


class EasiwiseFault(EasiwiseEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, field: str, name: str) -> None:
        super().__init__(coordinator)
        self._field = field
        self._attr_name = name
        self._attr_unique_id = f"{self._ssid}_fault_{field}"

    @property
    def is_on(self) -> bool:
        return bool(self._index.get(self._field))


def async_get_binary_sensors(
    coordinator: EasiwiseDataUpdateCoordinator,
) -> list[BinarySensorEntity]:
    entities: list[BinarySensorEntity] = [EasiwiseHeating(coordinator)]
    entities += [
        EasiwiseFault(coordinator, field, name) for field, name in FAULT_FIELDS.items()
    ]
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_binary_sensors(coordinator))

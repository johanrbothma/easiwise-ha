"""Base entity for EasiWise."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SSID, DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator


class EasiwiseEntity(CoordinatorEntity[EasiwiseDataUpdateCoordinator]):
    """Common device info + data accessors."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EasiwiseDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        ssid = coordinator.config_entry.data[CONF_SSID]
        self._ssid = ssid
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, ssid)},
            name="EasiWise Geyser",
            manufacturer="EasiWise",
            model="Smart Geyser Controller",
            sw_version=str(coordinator.data["index"].get("Vel", "")),
        )

    @property
    def _index(self) -> dict[str, Any]:
        return self.coordinator.data["index"]

    @property
    def _timer(self) -> dict[str, Any]:
        return self.coordinator.data["timer"]

    @property
    def _energy(self) -> dict[str, Any]:
        return self.coordinator.data["energy"]

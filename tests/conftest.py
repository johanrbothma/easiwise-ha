"""Shared test fixtures."""
from datetime import time  # noqa: F401

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easiwise.api import _coerce
from custom_components.easiwise.const import CONF_SSID, DOMAIN
from custom_components.easiwise.coordinator import EasiwiseDataUpdateCoordinator
from homeassistant.const import CONF_HOST


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading of the custom_components/ integration in tests."""
    yield


SAMPLE_INDEX = {
    "hh": "22", "mm": "30", "DD": "4", "MM": "7", "YY": "26",
    "GT": "53", "GBT": "58", "ST": "0", "Bst": "1", "Hol": "0",
    "SEE": "1", "WLE": "0", "WVS": "0", "GTE": "0", "EME": "0",
    "OTE": "0", "SPE": "0", "S1E": "0", "S2E": "0", "GON": "0",
    "ADO": "0", "Vem": "0", "Vel": "10", "UPD": "0", "PV": "0",
    "Hst": "0000000000", "Hed": "0000000000",
}
SAMPLE_TIMER = {
    "T1hn": "4", "T1mn": "30", "T1hf": "7", "T1mf": "0", "T1t": "60",
    "T2hn": "17", "T2mn": "0", "T2hf": "20", "T2mf": "0", "T2t": "60",
    "T3hn": "5", "T3mn": "30", "T3hf": "8", "T3mf": "0", "T3t": "55",
    "T4hn": "17", "T4mn": "0", "T4hf": "20", "T4mf": "0", "T4t": "55",
}
SAMPLE_ENERGY = {**{f"D{n}": str(n) for n in range(1, 32)}, "TA": "303"}


class FakeClient:
    """In-memory stand-in for EasiWiseClient."""

    def __init__(self, index, timer, energy):
        self._index, self._timer, self._energy = index, timer, energy
        self.calls: list[tuple] = []

    async def async_get_index(self):
        return dict(self._index)

    async def async_get_timer(self):
        return dict(self._timer)

    async def async_get_energy(self):
        return dict(self._energy)

    async def async_set_temp(self, temp):
        self.calls.append(("set_temp", temp))

    async def async_toggle_boost(self):
        self.calls.append(("toggle_boost",))

    async def async_toggle_holiday(self):
        self.calls.append(("toggle_holiday",))

    async def async_set_ado(self, on):
        self.calls.append(("set_ado", on))

    async def async_set_tariff(self, cents):
        self.calls.append(("set_tariff", cents))

    async def async_set_timer_times(self, params):
        self.calls.append(("times", params))

    async def async_set_timer_temps(self, params):
        self.calls.append(("temps", params))


@pytest.fixture
async def coordinator(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"},
        unique_id="EasiWise-1234",
    )
    entry.add_to_hass(hass)
    client = FakeClient(_coerce(SAMPLE_INDEX), _coerce(SAMPLE_TIMER), _coerce(SAMPLE_ENERGY))
    coord = EasiwiseDataUpdateCoordinator(hass, entry, client, 30)
    await coord.async_refresh()
    yield coord
    # Writes schedule a delayed refresh; cancel it so no timer lingers past the test.
    coord.cancel_pending_refresh()

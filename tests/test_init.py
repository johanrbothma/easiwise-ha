from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easiwise.const import CONF_SSID, DOMAIN
from tests.conftest import SAMPLE_ENERGY, SAMPLE_INDEX, SAMPLE_TIMER


async def test_setup_and_unload(hass, aioclient_mock):
    aioclient_mock.get("http://192.168.4.1/index", json=SAMPLE_INDEX)
    aioclient_mock.get("http://192.168.4.1/timer", json=SAMPLE_TIMER)
    aioclient_mock.get("http://192.168.4.1/energy", json=SAMPLE_ENERGY)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"},
        unique_id="EasiWise-1234",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert DOMAIN in hass.data and entry.entry_id in hass.data[DOMAIN]

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED

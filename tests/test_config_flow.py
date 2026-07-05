from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType

from custom_components.easiwise.const import CONF_SSID, DOMAIN


async def test_user_flow_success(hass, aioclient_mock):
    from tests.conftest import SAMPLE_ENERGY, SAMPLE_INDEX, SAMPLE_TIMER

    aioclient_mock.get("http://192.168.4.1/index", json=SAMPLE_INDEX)
    aioclient_mock.get("http://192.168.4.1/timer", json=SAMPLE_TIMER)
    aioclient_mock.get("http://192.168.4.1/energy", json=SAMPLE_ENERGY)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM

    with patch(
        "custom_components.easiwise.config_flow.EasiWiseClient.async_get_index",
        return_value={"GT": 50},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"},
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "EasiWise-1234"
    assert result["data"] == {CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"}


async def test_user_flow_cannot_connect(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    with patch(
        "custom_components.easiwise.config_flow.EasiWiseClient.async_get_index",
        side_effect=ConnectionError,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "1.2.3.4", CONF_SSID: "EasiWise-1234"},
        )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

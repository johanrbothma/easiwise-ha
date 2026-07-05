import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.easiwise.api import EasiWiseClient


async def test_get_index_parses_json(hass, aioclient_mock):
    aioclient_mock.get(
        "http://192.168.4.1/index",
        json={"GT": "53", "Bst": "1", "Hst": "0000000000"},
    )
    client = EasiWiseClient(async_get_clientsession(hass), "192.168.4.1")
    data = await client.async_get_index()
    assert data == {"GT": 53, "Bst": 1, "Hst": "0000000000"}


async def test_set_temp_posts_query_param(hass, aioclient_mock):
    aioclient_mock.post("http://192.168.4.1/settemp", text="")
    client = EasiWiseClient(async_get_clientsession(hass), "192.168.4.1")
    await client.async_set_temp(60)
    assert aioclient_mock.mock_calls[0][1].query["GBT"] == "60"


async def test_set_ado_off_sends_zero(hass, aioclient_mock):
    aioclient_mock.post("http://192.168.4.1/save", text="")
    client = EasiWiseClient(async_get_clientsession(hass), "192.168.4.1")
    await client.async_set_ado(False)
    assert aioclient_mock.mock_calls[0][1].query["ado"] == "0"

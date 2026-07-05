"""Config and options flow for EasiWise."""
from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol
from aiohttp import ClientError
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EasiWiseClient
from .const import CONF_SSID, DEFAULT_SCAN_INTERVAL, DOMAIN

STEP_USER_SCHEMA = vol.Schema(
    {vol.Required(CONF_HOST): str, vol.Required(CONF_SSID): str}
)


class EasiwiseConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for EasiWise."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_SSID])
            self._abort_if_unique_id_configured()
            client = EasiWiseClient(
                async_get_clientsession(self.hass), user_input[CONF_HOST]
            )
            try:
                await client.async_get_index()
            except (ClientError, ConnectionError, asyncio.TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=user_input[CONF_SSID], data=user_input
                )
        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return EasiwiseOptionsFlow()


class EasiwiseOptionsFlow(OptionsFlow):
    """Handle options (host + scan interval)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        entry = self.config_entry
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=entry.options.get(CONF_HOST, entry.data[CONF_HOST]),
                ): str,
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                    ),
                ): int,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

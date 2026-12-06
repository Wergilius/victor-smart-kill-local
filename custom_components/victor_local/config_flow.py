"""Config and options flow for Victor Smart-Kill (Local)."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback

from .const import (
    CONF_FORWARD,
    CONF_NAME,
    CONF_OFFLINE_HOURS,
    CONF_PORT,
    CONF_TOKEN,
    CONF_TRAP_ID,
    DEFAULT_FORWARD,
    DEFAULT_OFFLINE_HOURS,
    DEFAULT_PORT,
    DOMAIN,
)


class VictorLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add one trap per config entry."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            trap_id = str(user_input[CONF_TRAP_ID]).strip()
            token = str(user_input[CONF_TOKEN]).strip()
            await self.async_set_unique_id(trap_id)
            self._abort_if_unique_id_configured()
            if not trap_id.isdigit():
                errors[CONF_TRAP_ID] = "invalid_trap_id"
            elif len(token) < 20:
                errors[CONF_TOKEN] = "invalid_token"
            else:
                name = str(user_input.get(CONF_NAME, "")).strip()
                return self.async_create_entry(
                    title=name or f"Victor trap {trap_id}",
                    data={
                        CONF_TRAP_ID: trap_id,
                        CONF_TOKEN: token,
                        CONF_NAME: name,
                        CONF_PORT: user_input.get(CONF_PORT, DEFAULT_PORT),
                    },
                    options={
                        CONF_FORWARD: user_input.get(CONF_FORWARD, DEFAULT_FORWARD),
                        CONF_OFFLINE_HOURS: DEFAULT_OFFLINE_HOURS,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_TRAP_ID): str,
                vol.Required(CONF_TOKEN): str,
                vol.Optional(CONF_NAME, default=""): str,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Optional(CONF_FORWARD, default=DEFAULT_FORWARD): bool,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return VictorLocalOptionsFlow(entry)


class VictorLocalOptionsFlow(OptionsFlow):
    """Toggle forwarding and tune the offline threshold."""

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self._entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_FORWARD,
                    default=opts.get(CONF_FORWARD, DEFAULT_FORWARD),
                ): bool,
                vol.Optional(
                    CONF_OFFLINE_HOURS,
                    default=opts.get(CONF_OFFLINE_HOURS, DEFAULT_OFFLINE_HOURS),
                ): vol.All(int, vol.Range(min=1, max=168)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

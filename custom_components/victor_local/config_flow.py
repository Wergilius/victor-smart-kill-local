"""Config and options flow for Victor Smart-Kill Local."""
from __future__ import annotations

import ipaddress
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ADDRESS,
    CONF_FORWARD,
    CONF_NAME,
    CONF_OFFLINE_HOURS,
    CONF_PORT,
    CONF_SERIAL,
    CONF_TOKEN,
    CONF_TRAP_ID,
    DEFAULT_FORWARD,
    DEFAULT_OFFLINE_HOURS,
    DEFAULT_PORT,
    DOMAIN,
)


TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _clean_serial(value: Any) -> str:
    return str(value or "").strip().upper()


def _clean_address(value: Any) -> str | None:
    """Normalised IP address, "" for empty, None if not a valid IP."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return None


class VictorLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add one trap per config entry."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, Any] = {}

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
                return self._create(
                    trap_id,
                    token,
                    str(user_input.get(CONF_NAME, "")).strip(),
                    _clean_serial(user_input.get(CONF_SERIAL)),
                    user_input.get(CONF_PORT, DEFAULT_PORT),
                    user_input.get(CONF_FORWARD, DEFAULT_FORWARD),
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_TRAP_ID): str,
                vol.Required(CONF_TOKEN): TOKEN_SELECTOR,
                vol.Optional(CONF_NAME, default=""): str,
                vol.Optional(CONF_SERIAL, default=""): str,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Optional(CONF_FORWARD, default=DEFAULT_FORWARD): bool,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    async def async_step_integration_discovery(
        self, discovery_info: dict[str, Any]
    ) -> ConfigFlowResult:
        """An unconfigured trap reported to the local server."""
        trap_id = str(discovery_info[CONF_TRAP_ID])
        await self.async_set_unique_id(trap_id)
        self._abort_if_unique_id_configured()
        self._discovered = discovery_info
        self.context["title_placeholders"] = {"trap_id": trap_id}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        trap_id = str(self._discovered[CONF_TRAP_ID])
        if user_input is not None:
            return self._create(
                trap_id,
                str(self._discovered[CONF_TOKEN]),
                str(user_input.get(CONF_NAME, "")).strip(),
                _clean_serial(user_input.get(CONF_SERIAL)),
                DEFAULT_PORT,
                DEFAULT_FORWARD,
            )

        schema = vol.Schema(
            {
                vol.Optional(CONF_NAME, default=""): str,
                vol.Optional(CONF_SERIAL, default=""): str,
            }
        )
        return self.async_show_form(
            step_id="discovery_confirm",
            data_schema=schema,
            description_placeholders={
                "trap_id": trap_id,
                "ip": str(self._discovered.get("ip") or "?"),
            },
        )

    @callback
    def _create(
        self,
        trap_id: str,
        token: str,
        name: str,
        serial: str,
        port: int,
        forward: bool,
    ) -> ConfigFlowResult:
        return self.async_create_entry(
            title=name or f"Victor trap {trap_id}",
            data={
                CONF_TRAP_ID: trap_id,
                CONF_TOKEN: token,
                CONF_NAME: name,
                CONF_PORT: port,
            },
            options={
                CONF_FORWARD: forward,
                CONF_OFFLINE_HOURS: DEFAULT_OFFLINE_HOURS,
                CONF_SERIAL: serial,
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return VictorLocalOptionsFlow(entry)


class VictorLocalOptionsFlow(OptionsFlow):
    """Serial, forwarding and the offline threshold."""

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_SERIAL] = _clean_serial(user_input.get(CONF_SERIAL))
            address = _clean_address(user_input.get(CONF_ADDRESS))
            if address is None:
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                user_input[CONF_ADDRESS] = address
                return self.async_create_entry(title="", data=user_input)

        opts = {**self._entry.options, **(user_input or {})}
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SERIAL,
                    default=opts.get(CONF_SERIAL, ""),
                ): str,
                vol.Optional(
                    CONF_ADDRESS,
                    default=opts.get(CONF_ADDRESS, ""),
                ): str,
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
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

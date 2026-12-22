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
    CONF_KIND,
    CONF_NAME,
    CONF_OFFLINE_HOURS,
    CONF_PORT,
    CONF_SERIAL,
    CONF_TOKEN,
    CONF_TRAP_ID,
    DEFAULT_FORWARD,
    DEFAULT_OFFLINE_HOURS,
    DEFAULT_PORT,
    DEFAULT_TRAP_HOST,
    DOMAIN,
    KIND_SERVER,
    KIND_TRAP,
    SERVER_UNIQUE_ID,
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
    """One entry per trap, plus an optional entry for the server alone."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, Any] = {}

    def _server_entry(self) -> ConfigEntry | None:
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_KIND) == KIND_SERVER:
                return entry
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Start the local server, or add a trap whose token you already have."""
        if self._server_entry() is not None:
            return await self.async_step_trap()
        return self.async_show_menu(step_id="user", menu_options=["server", "trap"])

    async def async_step_server(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Run the local server with no trap yet; traps that report are discovered."""
        if self._server_entry() is not None:
            return self.async_abort(reason="server_already_configured")
        await self.async_set_unique_id(SERVER_UNIQUE_ID)
        errors: dict[str, str] = {}
        if user_input is not None:
            port = user_input.get(CONF_PORT, DEFAULT_PORT)
            if not 1 <= int(port) <= 65535:
                errors[CONF_PORT] = "invalid_port"
            else:
                return self.async_create_entry(
                    title="Victor local server",
                    data={CONF_KIND: KIND_SERVER, CONF_PORT: int(port)},
                    options={
                        CONF_FORWARD: user_input.get(CONF_FORWARD, DEFAULT_FORWARD)
                    },
                )

        schema = vol.Schema(
            {
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Optional(CONF_FORWARD, default=DEFAULT_FORWARD): bool,
            }
        )
        return self.async_show_form(
            step_id="server",
            data_schema=schema,
            errors=errors,
            description_placeholders={"trap_host": DEFAULT_TRAP_HOST},
        )

    async def async_step_trap(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a trap by hand with its captured token."""
        server_entry = self._server_entry()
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
                    user_input.get(CONF_PORT, self._default_port()),
                    user_input.get(CONF_FORWARD, DEFAULT_FORWARD),
                )

        fields: dict[Any, Any] = {
            vol.Required(CONF_TRAP_ID): str,
            vol.Required(CONF_TOKEN): TOKEN_SELECTOR,
            vol.Optional(CONF_NAME, default=""): str,
            vol.Optional(CONF_SERIAL, default=""): str,
        }
        # With a server entry the port and forwarding are set there.
        if server_entry is None:
            fields[vol.Optional(CONF_PORT, default=DEFAULT_PORT)] = int
            fields[vol.Optional(CONF_FORWARD, default=DEFAULT_FORWARD)] = bool
        return self.async_show_form(
            step_id="trap", data_schema=vol.Schema(fields), errors=errors
        )

    def _default_port(self) -> int:
        server_entry = self._server_entry()
        if server_entry is not None:
            return int(server_entry.data.get(CONF_PORT, DEFAULT_PORT))
        return DEFAULT_PORT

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
                self._default_port(),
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
                CONF_KIND: KIND_TRAP,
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
        if entry.data.get(CONF_KIND) == KIND_SERVER:
            return VictorServerOptionsFlow(entry)
        return VictorLocalOptionsFlow(entry)


class VictorServerOptionsFlow(OptionsFlow):
    """Forwarding for the server entry."""

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self.async_step_server()

    async def async_step_server(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_FORWARD,
                    default=self._entry.options.get(CONF_FORWARD, DEFAULT_FORWARD),
                ): bool,
            }
        )
        return self.async_show_form(step_id="server", data_schema=schema)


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

"""The Victor Smart-Kill Local integration."""
from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ADDRESS,
    CONF_FORWARD,
    CONF_KIND,
    CONF_NAME,
    CONF_PORT,
    CONF_SERIAL,
    CONF_TOKEN,
    CONF_TRAP_ID,
    DATA_ENTRIES,
    DATA_LOCK,
    DATA_SERVER,
    DEFAULT_FORWARD,
    DEFAULT_PORT,
    DOMAIN,
    KIND_SERVER,
)
from .provision import async_register_services
from .server import VictorLocalServer

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration-wide actions (victor_local.provision)."""
    async_register_services(hass)
    return True


async def _async_get_server(
    hass: HomeAssistant, entry: ConfigEntry
) -> VictorLocalServer:
    """Return the shared server, starting it for the first entry that needs it."""
    store = hass.data.setdefault(
        DOMAIN, {DATA_SERVER: None, DATA_ENTRIES: set(), DATA_LOCK: asyncio.Lock()}
    )

    # Serialize start-up so that with several entries only the first one starts
    # the shared server; the rest reuse it instead of fighting over port 443.
    async with store[DATA_LOCK]:
        server: VictorLocalServer | None = store[DATA_SERVER]
        if server is None:
            port = entry.data.get(CONF_PORT, DEFAULT_PORT)
            server = VictorLocalServer(hass, port)
            server.forward = entry.options.get(CONF_FORWARD, DEFAULT_FORWARD)
            try:
                await server.start()
            except OSError as exc:
                _LOGGER.error(
                    "Could not start the local server on port %s: %s. "
                    "Another add-on (e.g. an SSL proxy) may be using it.",
                    port,
                    exc,
                )
                raise
            store[DATA_SERVER] = server
        store[DATA_ENTRIES].add(entry.entry_id)
    return server


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the server entry or one trap. The HTTPS server is shared."""
    server = await _async_get_server(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    if entry.data.get(CONF_KIND) == KIND_SERVER:
        # Only keeps the server listening, so traps can be discovered before
        # any trap is configured. No devices or entities.
        server.forward = entry.options.get(CONF_FORWARD, server.forward)
        _LOGGER.info(
            "Local server listening on port %s; traps that report will be offered "
            "under Settings > Devices & Services (Discovered).",
            server.port,
        )
        return True

    server.register_trap(
        entry.data[CONF_TRAP_ID],
        entry.data[CONF_TOKEN],
        entry.data.get(CONF_NAME) or f"Victor trap {entry.data[CONF_TRAP_ID]}",
        entry.options.get(CONF_SERIAL) or entry.data.get(CONF_SERIAL),
        entry.options.get(CONF_ADDRESS),
    )
    # Options can toggle forwarding for any entry; apply the latest.
    server.forward = entry.options.get(CONF_FORWARD, server.forward)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload an entry and stop the server when the last one goes away."""
    is_server = entry.data.get(CONF_KIND) == KIND_SERVER
    if not is_server:
        unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        if not unloaded:
            return False

    store = hass.data.get(DOMAIN)
    if not store:
        return True

    lock = store.get(DATA_LOCK)
    async with lock if lock is not None else asyncio.Lock():
        server: VictorLocalServer | None = store.get(DATA_SERVER)
        if server is not None and not is_server:
            server.unregister_trap(entry.data[CONF_TRAP_ID])
        store[DATA_ENTRIES].discard(entry.entry_id)

        if not store[DATA_ENTRIES] and server is not None:
            await server.stop()
            store[DATA_SERVER] = None

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)

"""Diagnostics for Victor Smart-Kill Local.

Safe to attach to an issue: the trap token is redacted. Diagnostics can be
downloaded by any logged-in user, so tokens are never included here; an
administrator gets them with the victor_local.show_tokens action instead.
"""
from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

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
    DATA_SERVER,
    DEFAULT_PORT,
    DOMAIN,
    KIND_SERVER,
)
from .server import VictorLocalServer

# Report fields that may hold secrets; never part of a trap report today, but
# masked in case a firmware ever adds them.
_SECRET_WORDS = ("pass", "token", "key", "secret")


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    server: VictorLocalServer | None = hass.data.get(DOMAIN, {}).get(DATA_SERVER)

    if entry.data.get(CONF_KIND) == KIND_SERVER:
        return {
            "server": {
                "port": entry.data.get(CONF_PORT, DEFAULT_PORT),
                "forward_upstream": entry.options.get(CONF_FORWARD),
                "listening": server is not None,
                "configured_traps": sorted(server.traps) if server else [],
                "waiting_to_be_added": sorted(server.pending_ids()) if server else [],
            }
        }

    trap_id = entry.data[CONF_TRAP_ID]
    result: dict[str, Any] = {
        "trap": {
            "trap_id": trap_id,
            "name": entry.data.get(CONF_NAME) or entry.title,
            "token": "**REDACTED**" if entry.data.get(CONF_TOKEN) else None,
            "serial": entry.options.get(CONF_SERIAL) or entry.data.get(CONF_SERIAL),
            "address": entry.options.get(CONF_ADDRESS) or None,
            "port": entry.data.get(CONF_PORT, DEFAULT_PORT),
            "forward_upstream": entry.options.get(CONF_FORWARD),
            "offline_after_hours": entry.options.get(CONF_OFFLINE_HOURS),
        },
    }

    if server is not None:
        latest = server.latest(trap_id) or {}
        result["state"] = {
            "total_kills": server.count(trap_id),
            "last_kill_date": _iso(server.last_kill_date(trap_id)),
            "last_report_date": _iso(server.last_report_date(trap_id)),
            "last_ip": server.last_ip(trap_id),
            "last_report": _masked(latest.get("data") or {}),
        }
    return result


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def _masked(data: dict[str, Any]) -> dict[str, Any]:
    return {
        key: ("**REDACTED**" if any(w in key.lower() for w in _SECRET_WORDS) else value)
        for key, value in data.items()
    }

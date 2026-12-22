"""The victor_local.show_tokens action.

A trap's token is tied to its firmware and cannot be generated again, so users
need a way to keep a copy. This action returns the tokens of all configured
traps. It is registered as an admin-only action and only returns a response;
the tokens are never written to the log.
"""
from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceResponse, callback

from .const import (
    CONF_KIND,
    CONF_NAME,
    CONF_SERIAL,
    CONF_TOKEN,
    CONF_TRAP_ID,
    DOMAIN,
    KIND_SERVER,
)


@callback
def async_show_tokens(hass: HomeAssistant) -> ServiceResponse:
    traps = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get(CONF_KIND) == KIND_SERVER or CONF_TOKEN not in entry.data:
            continue
        traps.append(
            {
                "name": entry.data.get(CONF_NAME) or entry.title,
                "trap_id": entry.data[CONF_TRAP_ID],
                "serial": entry.options.get(CONF_SERIAL)
                or entry.data.get(CONF_SERIAL)
                or "",
                "token": entry.data[CONF_TOKEN],
            }
        )
    traps.sort(key=lambda t: t["trap_id"])
    return {
        "note": "Keep these tokens somewhere safe and do not share them.",
        "traps": traps,
    }

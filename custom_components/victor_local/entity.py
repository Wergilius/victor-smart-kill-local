"""Shared entity base for Victor Smart-Kill Local.

Names and device info mirror the cloud integration (toreamun/
victorsmartkill-homeassistant) so that entity_ids line up. With
has_entity_name = False and a name of "<trap name> <suffix>", Home Assistant
derives the same entity_id the cloud integration did, e.g.
sensor.<trap>_total_kills. Remove the old integration first so the ids are
free, and give the trap here the exact same name it had there.
"""
from __future__ import annotations

import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import (
    CONF_NAME,
    CONF_OFFLINE_HOURS,
    CONF_TRAP_ID,
    DATA_SERVER,
    DEFAULT_OFFLINE_HOURS,
    DOMAIN,
    MANUFACTURER,
    SIGNAL_UPDATE,
)
from .server import VictorLocalServer


class VictorTrapEntity(Entity):
    """Base class tying an entity to one trap on the shared server."""

    _attr_should_poll = False
    # Full "<device> <suffix>" naming, matching the cloud integration, so
    # entity_ids are identical for a drop-in replacement.
    _attr_has_entity_name = False

    def __init__(self, hass, entry: ConfigEntry, name_suffix: str) -> None:
        self._entry = entry
        self._trap_id = entry.data[CONF_TRAP_ID]
        self._server: VictorLocalServer = hass.data[DOMAIN][DATA_SERVER]
        self._name_suffix = name_suffix
        self._device_name = entry.data.get(CONF_NAME) or f"Victor trap {self._trap_id}"
        self._attr_unique_id = f"{self._trap_id}_{name_suffix.replace(' ', '_')}"

    @property
    def name(self) -> str:
        return f"{self._device_name} {self._name_suffix}"

    @property
    def device_info(self) -> DeviceInfo:
        report = self._report or {}
        return DeviceInfo(
            identifiers={(DOMAIN, self._trap_id)},
            name=self._device_name,
            manufacturer=MANUFACTURER,
            model="Smart-Kill",
            sw_version=report.get("firmware_version_string") or None,
            hw_version=report.get("board_type") or None,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_UPDATE.format(self._trap_id),
                self._handle_update,
            )
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def _report(self) -> dict[str, Any] | None:
        latest = self._server.latest(self._trap_id)
        return latest["data"] if latest else None

    @property
    def _last_seen(self) -> datetime.datetime | None:
        return self._server.last_report_date(self._trap_id)

    def _is_online(self) -> bool | None:
        """True/False if reported within the offline threshold, None if never."""
        last = self._last_seen
        if last is None:
            return None
        hours = self._entry.options.get(CONF_OFFLINE_HOURS, DEFAULT_OFFLINE_HOURS)
        age = datetime.datetime.now(datetime.timezone.utc) - last
        return age <= datetime.timedelta(hours=hours)

    @property
    def available(self) -> bool:
        # Go unavailable when the trap has been silent past the offline
        # threshold (or never reported), like other integrations do when a
        # device is unreachable. The online sensor and reset button override
        # this and stay available. A shared 5-minute timer on the online sensor
        # re-evaluates this without needing a new report.
        return bool(self._is_online())

    def _num(self, field: str) -> float | None:
        report = self._report
        if report is None or field not in report:
            return None
        try:
            value = float(report[field])
        except (TypeError, ValueError):
            return None
        # The trap sends whole numbers as strings ("54"); keep them whole so the
        # UI shows 54 %, not 54.0 %.
        return int(value) if value.is_integer() else value

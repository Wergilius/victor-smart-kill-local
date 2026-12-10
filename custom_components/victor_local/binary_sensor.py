"""Binary sensors for Victor Smart-Kill Local."""
from __future__ import annotations

import datetime

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VictorTrapEntity

REFRESH_INTERVAL = datetime.timedelta(minutes=5)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        [
            CapturePresentBinarySensor(hass, entry),
            OnlineBinarySensor(hass, entry),
            ErrorBinarySensor(hass, entry),
        ]
    )


class CapturePresentBinarySensor(VictorTrapEntity, BinarySensorEntity):
    """On when the trap reports something currently caught.

    Named "capture" with the occupancy device class to match the cloud
    integration's entity_id and icon. On while kills_present > 0, off once the
    trap reports it cleared. The total_kills sensor keeps the cumulative count,
    and the moment it rises is a clean automation trigger for "new catch".
    """

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_icon = "mdi:emoticon-dead-outline"

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "capture")

    @property
    def is_on(self) -> bool | None:
        present = self._num("kills_present")
        if present is None:
            return None
        return present > 0


class OnlineBinarySensor(VictorTrapEntity, BinarySensorEntity):
    """On while the trap has reported within the offline threshold.

    Always available itself (it is the thing that reports online/offline). Its
    5-minute timer refreshes every entity of the trap, so the others can flip to
    unavailable when the trap goes silent without a new report arriving.
    """

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "online")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._async_refresh, REFRESH_INTERVAL
            )
        )

    @callback
    def _async_refresh(self, _now) -> None:
        self._server.refresh(self._trap_id)

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool | None:
        return self._is_online()

    @property
    def extra_state_attributes(self):
        # The trap cannot be asked which Wi-Fi it uses; its address is the
        # closest hint (and matches the router's client list).
        ip = self._server.last_ip(self._trap_id)
        return {"ip_address": ip} if ip else {}


class ErrorBinarySensor(VictorTrapEntity, BinarySensorEntity):
    """On when the trap reports a non-zero error code."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "error")

    @property
    def is_on(self) -> bool | None:
        code = self._num("error_code")
        if code is None:
            return None
        return code != 0

    @property
    def extra_state_attributes(self):
        code = self._num("error_code")
        return {"error_code": int(code)} if code is not None else {}

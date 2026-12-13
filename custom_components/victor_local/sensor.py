"""Sensors for Victor Smart-Kill Local.

Entity names mirror the cloud integration so entity_ids match for a drop-in
replacement. All sensors are diagnostic, as in the cloud integration.
"""
from __future__ import annotations

import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VictorTrapEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        [
            TotalKillsSensor(hass, entry),
            BatteryLevelSensor(hass, entry),
            RssiSensor(hass, entry),
            TemperatureSensor(hass, entry),
            LastKillDateSensor(hass, entry),
            LastReportDateSensor(hass, entry),
            IpAddressSensor(hass, entry),
        ]
    )


class IpAddressSensor(VictorTrapEntity, SensorEntity):
    """Address the trap last reported from.

    The trap cannot be asked which Wi-Fi it is on; its address is the closest
    hint and matches the router's client list. Kept available while the trap is
    offline, since the last known address is exactly what you look for then.
    """

    _attr_icon = "mdi:ip-network"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "ip address")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str | None:
        return self._server.last_ip(self._trap_id)


class TotalKillsSensor(VictorTrapEntity, SensorEntity):
    # Counted locally: fw 2.0.17 always reports total_kills_reported = 0, which
    # is why the Victor app and the old integration never showed a total. This
    # counts kills_present transitions instead. Survives restarts; reset with
    # the trap's reset button.
    _attr_icon = "mdi:counter"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    # Stored locally, so still shown while the trap is offline.
    @property
    def available(self) -> bool:
        return True

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "total kills")

    @property
    def native_value(self):
        return self._server.count(self._trap_id)


class BatteryLevelSensor(VictorTrapEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "battery level")

    @property
    def native_value(self):
        return self._num("battery_level")


class RssiSensor(VictorTrapEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "wireless network rssi")

    @property
    def native_value(self):
        return self._num("wireless_network_rssi")


class TemperatureSensor(VictorTrapEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "temperature")

    @property
    def native_value(self):
        # fw 2.0.17 reports 0 here.
        return self._num("temperature")


class LastKillDateSensor(VictorTrapEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:emoticon-dead-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    # Stored locally, so still shown while the trap is offline.
    @property
    def available(self) -> bool:
        return True

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "last kill date")

    @property
    def native_value(self) -> datetime.datetime | None:
        return self._server.last_kill_date(self._trap_id)


class LastReportDateSensor(VictorTrapEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    # Stored locally, so still shown while the trap is offline.
    @property
    def available(self) -> bool:
        return True

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "last report date")

    @property
    def native_value(self) -> datetime.datetime | None:
        return self._last_seen

    @property
    def extra_state_attributes(self):
        """Expose every field of the latest raw report for inspection."""
        report = self._report
        return dict(report) if report else {}

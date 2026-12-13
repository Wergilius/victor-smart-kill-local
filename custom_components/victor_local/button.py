"""Buttons to correct the local catch counter for a trap."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VictorTrapEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ResetCountButton(hass, entry), AddCatchButton(hass, entry)])


class ResetCountButton(VictorTrapEntity, ButtonEntity):
    """Set the locally counted catch total back to zero."""

    _attr_icon = "mdi:counter"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "reset total kills")

    @property
    def available(self) -> bool:
        # Usable even when the trap is offline.
        return True

    async def async_press(self) -> None:
        await self._server.reset_count(self._trap_id)


class AddCatchButton(VictorTrapEntity, ButtonEntity):
    """Add one to the catch total, for a catch the trap never reported."""

    _attr_icon = "mdi:plus-circle-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hass, entry):
        super().__init__(hass, entry, "add catch")

    @property
    def available(self) -> bool:
        # A missed catch is often found while the trap is offline.
        return True

    async def async_press(self) -> None:
        await self._server.add_catch(self._trap_id)

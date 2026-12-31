"""Notification-confirmed effect/normal light (on/off only)."""
from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .connection import BerbelConnection
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([BerbelEffectLight(entry.runtime_data)])


class BerbelEffectLight(LightEntity):
    _attr_has_entity_name = True
    _attr_name = "Effect light"
    _attr_should_poll = False
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(self, connection: BerbelConnection):
        self._connection = connection
        self._attr_unique_id = f"{connection.address}_effect_light"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )

    @property
    def available(self) -> bool:
        return self._connection.available

    @property
    def is_on(self) -> bool | None:
        state = self._connection.state
        return state.effect if self.available and state is not None else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._connection.set_effect(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._connection.set_effect(False)

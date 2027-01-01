"""Notification-confirmed hood lights (on/off only)."""
from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .connection import BerbelConnection
from .const import DOMAIN, LightChannel


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    connection = entry.runtime_data
    # Keep the existing effect entity and its identity. The cooktop has no
    # separate presence flag in CF, so expose it independently of dimming.
    async_add_entities([BerbelEffectLight(connection), BerbelCooktopLight(connection)])

    # Connection initialization follows platform setup. Discover ceiling
    # support from a ready session; add at most once per config-entry load.
    ceiling_added = False

    @callback
    def add_ceiling_if_supported() -> None:
        nonlocal ceiling_added
        if (
            not ceiling_added and connection.available
            and connection.supports_light(LightChannel.CEILING)
        ):
            async_add_entities([BerbelCeilingLight(connection)])
            ceiling_added = True
            unsubscribe()

    unsubscribe = connection.subscribe(add_ceiling_if_supported)
    entry.async_on_unload(unsubscribe)
    add_ceiling_if_supported()


class BerbelLight(LightEntity):
    """Common push-state and serialized control for each light channel."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}
    _channel: LightChannel

    def __init__(self, connection: BerbelConnection):
        self._connection = connection
        self._attr_unique_id = f"{connection.address}_{self._channel.value}_light"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )

    @property
    def available(self) -> bool:
        return self._connection.available and self._connection.supports_light(self._channel)

    @property
    def is_on(self) -> bool | None:
        state = self._connection.state
        return getattr(state, self._channel.value) if self.available and state is not None else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._connection.set_light(self._channel, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._connection.set_light(self._channel, False)


class BerbelEffectLight(BerbelLight):
    _attr_name = "Effect light"
    _channel = LightChannel.EFFECT


class BerbelCooktopLight(BerbelLight):
    _attr_name = "Cooktop light"
    _channel = LightChannel.COOKTOP


class BerbelCeilingLight(BerbelLight):
    _attr_name = "Ceiling light"
    _channel = LightChannel.CEILING

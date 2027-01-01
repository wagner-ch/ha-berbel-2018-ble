"""Confirmed on/off and capability-gated estimated brightness."""
from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .brightness import brightness_from_level, level_from_brightness
from .connection import BerbelConnection
from .const import DOMAIN, LightChannel

# The shared connection lock serializes writes; HA must allow an off request
# to reach an in-flight slider operation and interrupt it.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    connection = entry.runtime_data
    # Keep the existing effect entity and its identity. The cooktop has no
    # separate presence flag in CF, so expose it independently of dimming.
    async_add_entities([BerbelEffectLight(connection, entry), BerbelCooktopLight(connection, entry)])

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
            async_add_entities([BerbelCeilingLight(connection, entry)])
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

    def __init__(self, connection: BerbelConnection, entry: BerbelConfigEntry):
        self._connection = connection
        self._entry = entry
        self._attr_unique_id = f"{connection.address}_{self._channel.value}_light"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )
        self._refresh_color_modes()

    @property
    def available(self) -> bool:
        return self._connection.available and self._connection.supports_light(self._channel)

    @property
    def is_on(self) -> bool | None:
        state = self._connection.state
        return getattr(state, self._channel.value) if self.available and state is not None else None

    def _refresh_color_modes(self) -> None:
        # Assign HA's entity attributes when CF arrives (also invalidates HA's
        # cached capability attributes). Keep last capability while offline.
        if self._connection.config is None:
            return
        mode = ColorMode.BRIGHTNESS if self._connection.supports_dimming(self._channel) else ColorMode.ONOFF
        if mode != self._attr_color_mode:
            self._attr_color_mode = mode
            self._attr_supported_color_modes = {mode}

    @property
    def brightness(self) -> int | None:
        estimate = self._connection.brightness_estimate(self._channel)
        return brightness_from_level(estimate.level) if estimate is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not self._connection.supports_dimming(self._channel):
            return {}
        estimate = self._connection.brightness_estimate(self._channel)
        return {
            "brightness_estimated": True,
            "brightness_estimate_known": estimate is not None,
            "estimated_level": estimate.level if estimate else None,
            "next_dimming_direction": ("up" if estimate.direction == 1 else "down") if estimate else None,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._refresh_color_modes()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self._refresh_color_modes()
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if brightness == 0:
            await self.async_turn_off()
        elif brightness is not None and self._connection.supports_dimming(self._channel):
            await self._connection.set_brightness(
                self._entry, self._channel, level_from_brightness(brightness)
            )
        else:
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

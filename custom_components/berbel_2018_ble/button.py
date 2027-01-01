"""One-second relative dimming buttons for the owner-approved beta."""
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .const import DIM_DEFAULT_SECONDS, DOMAIN, LightChannel


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    connection = entry.runtime_data
    added: set[LightChannel] = set()

    @callback
    def add_supported_buttons() -> None:
        if not connection.available:
            return
        channels = [
            channel for channel in LightChannel
            if channel not in added and connection.supports_dimming(channel)
        ]
        if channels:
            async_add_entities([BerbelDimButton(entry, channel) for channel in channels])
            added.update(channels)
        if len(added) == len(LightChannel):
            unsubscribe()

    unsubscribe = connection.subscribe(add_supported_buttons)
    entry.async_on_unload(unsubscribe)
    add_supported_buttons()


class BerbelDimButton(ButtonEntity):
    """Press once to request a relative pulse; the hood chooses the direction."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_icon = "mdi:brightness-6"

    def __init__(self, entry: BerbelConfigEntry, channel: LightChannel) -> None:
        self._entry = entry
        self._connection = entry.runtime_data
        self._channel = channel
        self._attr_translation_key = f"dim_{channel.value}"
        self._attr_unique_id = f"{self._connection.address}_{channel.value}_dim"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )

    @property
    def available(self) -> bool:
        return self._connection.dim_button_available(self._channel)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    async def async_press(self) -> None:
        await self._connection.dim_light(self._entry, self._channel, DIM_DEFAULT_SECONDS)

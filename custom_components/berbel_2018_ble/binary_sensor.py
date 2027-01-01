"""Notification-confirmed status of the hood's post-run timer."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .connection import BerbelConnection
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([BerbelPostRunActive(entry.runtime_data)])


class BerbelPostRunActive(BinarySensorEntity):
    """Read the actual TX trailing flag, independent of how it was activated."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_icon = "mdi:timer-outline"
    _attr_translation_key = "post_run_active"

    def __init__(self, connection: BerbelConnection) -> None:
        self._connection = connection
        self._attr_unique_id = f"{connection.address}_post_run_active"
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
        return state.trailing if self.available and state is not None else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

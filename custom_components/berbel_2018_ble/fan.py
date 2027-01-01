"""Notification-confirmed fan power and ordinary speed control."""
from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .connection import BerbelConnection
from .const import DOMAIN, FAN_SPEED_COUNT
from .protocol import fan_level_to_percentage, percentage_to_fan_level


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([BerbelFan(entry.runtime_data)])


class BerbelFan(FanEntity):
    """Fan state comes only from the active shared BLE session."""

    _attr_has_entity_name = True
    _attr_name = "Fan"
    _attr_should_poll = False
    _attr_speed_count = FAN_SPEED_COUNT
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED | FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
    )

    def __init__(self, connection: BerbelConnection):
        self._connection = connection
        self._attr_unique_id = f"{connection.address}_fan"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )

    @property
    def available(self) -> bool:
        state = self._connection.state
        return bool(self._connection.available and state is not None and state.fan_level is not None)

    @property
    def percentage(self) -> int | None:
        state = self._connection.state
        return fan_level_to_percentage(state.fan_level) if self.available and state is not None else None

    @property
    def is_on(self) -> bool | None:
        state = self._connection.state
        return state.fan_level > 0 if self.available and state is not None and state.fan_level is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, int | None]:
        state = self._connection.state
        return {"fan_level": state.fan_level if self.available and state is not None else None}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    async def async_set_percentage(self, percentage: int) -> None:
        try:
            level = percentage_to_fan_level(percentage)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
        await self._connection.set_fan_level(level)

    async def async_turn_on(
        self, percentage: int | None = None, preset_mode: str | None = None, **kwargs: Any
    ) -> None:
        if preset_mode is not None:
            raise HomeAssistantError("Berbel fan presets are not supported")
        if percentage is not None:
            await self.async_set_percentage(percentage)
        else:
            await self._connection.turn_fan_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._connection.set_fan_level(0)

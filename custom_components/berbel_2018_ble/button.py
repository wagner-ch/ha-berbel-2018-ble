"""Lift selection and post-run controls."""
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BerbelConfigEntry
from .const import DOMAIN, LiftCommand


async def async_setup_entry(
    hass: HomeAssistant, entry: BerbelConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    connection = entry.runtime_data
    lift_added = False
    post_run_added = False

    @callback
    def add_supported_buttons() -> None:
        nonlocal lift_added, post_run_added
        if not connection.available:
            return
        if not lift_added and connection.supports_lift():
            async_add_entities([BerbelLiftButton(entry, command) for command in LiftCommand])
            lift_added = True
        # CF reports automatic post-run configuration, not manual support.
        # The 2018 app exposes manual post-run without a separate presence bit.
        if not post_run_added:
            async_add_entities([BerbelPostRunButton(entry)])
            post_run_added = True
        if lift_added and post_run_added:
            unsubscribe()

    unsubscribe = connection.subscribe(add_supported_buttons)
    entry.async_on_unload(unsubscribe)
    add_supported_buttons()


class BerbelLiftButton(ButtonEntity):
    """Select a lift direction or clear the current selection."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: BerbelConfigEntry, command: LiftCommand) -> None:
        self._connection = entry.runtime_data
        self._command = command
        self._attr_translation_key = f"lift_{command.value}"
        self._attr_unique_id = f"{self._connection.address}_lift_{command.value}"
        self._attr_icon = {
            LiftCommand.UP: "mdi:arrow-up-bold",
            LiftCommand.DOWN: "mdi:arrow-down-bold",
            LiftCommand.STOP: "mdi:stop",
        }[command]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )

    @property
    def available(self) -> bool:
        return self._connection.lift_button_available(self._command)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    async def async_press(self) -> None:
        await self._connection.set_lift_selection(self._command)


class BerbelPostRunButton(ButtonEntity):
    """Start the hood's own after-run timer."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_icon = "mdi:timer-outline"
    _attr_translation_key = "start_post_run"

    def __init__(self, entry: BerbelConfigEntry) -> None:
        self._connection = entry.runtime_data
        self._attr_unique_id = f"{self._connection.address}_start_post_run"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._connection.address)},
            manufacturer="berbel",
            name="Berbel hood",
            model="2018 BLE",
        )

    @property
    def available(self) -> bool:
        return self._connection.post_run_button_available

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._connection.subscribe(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    async def async_press(self) -> None:
        await self._connection.start_post_run()

"""Integration actions for relative dimming, supervised lift testing and diagnostics."""
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service

from .const import DIM_DEFAULT_SECONDS, DIM_SECONDS, DIM_TEST_SECONDS, DOMAIN, LiftCommand, LightChannel


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    def loaded_entry():
        # This integration intentionally supports exactly one hood.
        entries = [
            entry for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]
        if len(entries) != 1:
            raise ServiceValidationError("Exactly one Berbel hood must be loaded")
        return entries[0]

    async def capture_dimming_diagnostics(call: ServiceCall) -> None:
        entry = loaded_entry()
        entry.runtime_data.start_dimming_capture(entry)

    async def test_dimming_pulse(call: ServiceCall) -> None:
        if call.data["supervised"] is not True:
            raise ServiceValidationError("Confirm that you are watching the hood and have the remote")
        entry = loaded_entry()
        seconds = call.data["seconds"]
        if isinstance(seconds, str):
            seconds = float(seconds)
        await entry.runtime_data.test_dimming_pulse(
            entry, LightChannel(call.data["light"]), seconds
        )

    async def dim_light(call: ServiceCall) -> None:
        entry = loaded_entry()
        await entry.runtime_data.dim_light(
            entry, LightChannel(call.data["light"]), call.data["seconds"]
        )

    async def test_lift_command(call: ServiceCall) -> None:
        if call.data["supervised"] is not True:
            raise ServiceValidationError(
                "Confirm that the lift path is clear, you are watching the hood and have the remote"
            )
        entry = loaded_entry()
        await entry.runtime_data.test_lift_command(LiftCommand(call.data["command"]))

    async_register_admin_service(
        hass, DOMAIN, "test_lift_command", test_lift_command,
        schema=vol.Schema({
            vol.Required("command"): vol.In([command.value for command in LiftCommand]),
            vol.Required("supervised"): bool,
        }),
    )
    async_register_admin_service(
        hass, DOMAIN, "dim_light", dim_light,
        schema=vol.Schema({
            vol.Required("light"): vol.In([channel.value for channel in LightChannel]),
            vol.Optional("seconds", default=DIM_DEFAULT_SECONDS): vol.In(DIM_SECONDS),
        }),
    )
    async_register_admin_service(
        hass, DOMAIN, "capture_dimming_diagnostics", capture_dimming_diagnostics,
        schema=vol.Schema({}),
    )
    async_register_admin_service(
        hass, DOMAIN, "test_dimming_pulse", test_dimming_pulse,
        schema=vol.Schema({
            vol.Required("light"): vol.In([channel.value for channel in LightChannel]),
            vol.Required("seconds"): vol.In((*DIM_TEST_SECONDS, "0.5", "1", "2")),
            vol.Required("supervised"): bool,
        }),
    )

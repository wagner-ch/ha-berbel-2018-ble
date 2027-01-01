"""Manually requested, admin-only diagnostic action."""
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    async def capture_dimming_diagnostics(call: ServiceCall) -> None:
        # This integration intentionally supports exactly one hood.
        entries = [
            entry for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]
        if len(entries) != 1:
            raise ServiceValidationError("Exactly one Berbel hood must be loaded")
        entry = entries[0]
        entry.runtime_data.start_dimming_capture(entry)

    async_register_admin_service(
        hass, DOMAIN, "capture_dimming_diagnostics", capture_dimming_diagnostics,
        schema=vol.Schema({}),
    )

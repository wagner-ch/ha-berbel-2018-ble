"""Downloadable config-entry diagnostics, with no MAC address in the output."""
from homeassistant.core import HomeAssistant

from . import BerbelConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BerbelConfigEntry
) -> dict:
    data = entry.runtime_data.diagnostics()
    # BlueZ errors may repeat the target address or D-Bus device path.
    address = entry.runtime_data.address
    if isinstance(data.get("last_error"), str):
        error = data["last_error"]
        for value in (address, address.lower(), address.replace(":", "_"),
                      address.lower().replace(":", "_")):
            error = error.replace(value, "**REDACTED**")
        data["last_error"] = error
    return data

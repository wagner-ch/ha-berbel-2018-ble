"""Native Berbel 2018 BLE integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .connection import BerbelConnection
from .const import CONF_ADAPTER, ADAPTER_AUTO

PLATFORMS = [Platform.LIGHT, Platform.FAN]
type BerbelConfigEntry = ConfigEntry[BerbelConnection]


async def async_setup_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    connection = BerbelConnection(
        hass, entry.data[CONF_ADDRESS], entry.data.get(CONF_ADAPTER, ADAPTER_AUTO)
    )
    entry.runtime_data = connection
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    connection.start(entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    return True

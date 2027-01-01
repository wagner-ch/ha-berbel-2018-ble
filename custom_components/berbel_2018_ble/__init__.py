"""Native Berbel 2018 BLE integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.helpers import config_validation as cv
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .connection import BerbelConnection
from .const import CONF_ADAPTER, ADAPTER_AUTO, DOMAIN
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.LIGHT, Platform.FAN, Platform.BUTTON, Platform.BINARY_SENSOR]
type BerbelConfigEntry = ConfigEntry[BerbelConnection]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    connection = BerbelConnection(
        hass, entry.data[CONF_ADDRESS], entry.data.get(CONF_ADAPTER, ADAPTER_AUTO), entry.options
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

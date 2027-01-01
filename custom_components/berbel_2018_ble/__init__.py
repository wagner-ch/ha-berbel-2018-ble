"""Native Berbel 2018 BLE integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .connection import BerbelConnection
from .const import CONF_ADAPTER, ADAPTER_AUTO, DOMAIN, LightChannel
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.LIGHT, Platform.FAN, Platform.BUTTON, Platform.BINARY_SENSOR]
type BerbelConfigEntry = ConfigEntry[BerbelConnection]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_setup_services(hass)
    return True


def _remove_legacy_dim_buttons(hass: HomeAssistant, entry: BerbelConfigEntry) -> None:
    """Remove only this hood's retired fixed-pulse button registry entries."""
    registry = er.async_get(hass)
    address = entry.data[CONF_ADDRESS]
    for channel in LightChannel:
        entity_id = registry.async_get_entity_id(
            Platform.BUTTON, DOMAIN, f"{address}_{channel.value}_dim"
        )
        if entity_id is None:
            continue
        entity = registry.async_get(entity_id)
        if entity is not None and entity.config_entry_id == entry.entry_id:
            registry.async_remove(entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    connection = BerbelConnection(
        hass, entry.data[CONF_ADDRESS], entry.data.get(CONF_ADAPTER, ADAPTER_AUTO), entry.options
    )
    entry.runtime_data = connection
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_legacy_dim_buttons(hass, entry)
    connection.start(entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    return True

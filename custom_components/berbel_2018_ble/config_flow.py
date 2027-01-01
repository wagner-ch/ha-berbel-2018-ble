"""Manual setup for one local Berbel 2018 hood."""
import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback

from .brightness import DEFAULT_SWEEP_SECONDS, MAX_PULSE_SECONDS, MIN_SWEEP_SECONDS, sweep_option
from .const import ADAPTER_AUTO, CONF_ADAPTER, DEFAULT_ADDRESS, DOMAIN, LightChannel


class BerbelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return BerbelOptionsFlow()

    async def async_step_user(self, user_input=None):
        # v0.1 intentionally supports one hood; the local primary service is shared.
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors = {}
        address = DEFAULT_ADDRESS
        adapter = ADAPTER_AUTO
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper().replace("-", ":")
            adapter = user_input[CONF_ADAPTER].strip().lower()
            if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address):
                errors[CONF_ADDRESS] = "invalid_address"
            if not re.fullmatch(r"auto|hci[0-9]+", adapter):
                errors[CONF_ADAPTER] = "invalid_adapter"
            if not errors:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Berbel hood",
                    data={CONF_ADDRESS: address, CONF_ADAPTER: adapter},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_ADDRESS, default=address): str,
                vol.Required(CONF_ADAPTER, default=adapter): str,
            }),
            errors=errors,
        )


class BerbelOptionsFlow(config_entries.OptionsFlowWithReload):
    """Adjust per-light sweep estimates without executing any commands."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        schema = vol.Schema({
            vol.Required(
                sweep_option(channel.value),
                default=self.config_entry.options.get(sweep_option(channel.value), DEFAULT_SWEEP_SECONDS),
            ): vol.All(vol.Coerce(float), vol.Range(min=MIN_SWEEP_SECONDS, max=MAX_PULSE_SECONDS))
            for channel in LightChannel
        })
        return self.async_show_form(step_id="init", data_schema=schema)

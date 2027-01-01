# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Configure the ReefManager and select optional measurement ports."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthError, ReefClient, validate_host, DIAGNOSTICS, ENDPOINTS
from .const import CONF_KH_PORT, CONF_TEMP_PORT, DEVICE_NAME, DOMAIN


PIN_FIELD = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))


class ReefManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                host = validate_host(user_input[CONF_HOST])
            except (ValueError, AttributeError):
                errors[CONF_HOST] = "invalid_host"
            else:
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()
                self._pin = user_input.get(CONF_PASSWORD, "")
                client = ReefClient(async_get_clientsession(self.hass), host, self._pin)
                try:
                    await client.authenticate(validate=True)
                except AuthError as err:
                    errors["base"] = err.reason
                    return self._user_form(user_input, errors)
                data = await client.read_all(ENDPOINTS + DIAGNOSTICS)
                if not any(data.get(k) is not None for k in ("ph", "containers", "temperature")):
                    errors["base"] = "cannot_connect"
                else:
                    self._host = host
                    self._containers = data["containers"] or {}
                    self._controls = (data["temperature"] or {}).get("controls", [])
                    self._name = (data["device"] or {}).get("name") or DEVICE_NAME
                    return await self.async_step_ports()
        return self._user_form(user_input, errors)

    def _user_form(self, user_input, errors):
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str,
                                    vol.Optional(CONF_PASSWORD): PIN_FIELD}),
            errors=errors,
        )

    async def async_step_ports(self, user_input=None):
        kh = {"none": "—"}
        kh.update({str(port): f"{row['name']} (Port {port})" for port, row in self._containers.items()})
        temp = {"none": "—"}
        temp.update({str(int(row["port"])): f"{row.get('name') or 'Temperature'} (Port {int(row['port'])})"
                     for row in self._controls})
        defaults = [str(port) for port, row in self._containers.items() if row["name"].casefold() == "kh"]
        kh_default = defaults[0] if len(defaults) == 1 else "none"
        temp_default = list(temp)[1] if len(temp) == 2 else "none"
        if user_input is not None:
            return self.async_create_entry(title=self._name, data={
                CONF_HOST: self._host,
                **({CONF_PASSWORD: self._pin} if self._pin else {}),
                CONF_KH_PORT: int(user_input[CONF_KH_PORT]) if user_input[CONF_KH_PORT] != "none" else None,
                CONF_TEMP_PORT: int(user_input[CONF_TEMP_PORT]) if user_input[CONF_TEMP_PORT] != "none" else None,
            })
        return self.async_show_form(step_id="ports", data_schema=vol.Schema({
            vol.Required(CONF_KH_PORT, default=kh_default): vol.In(kh),
            vol.Required(CONF_TEMP_PORT, default=temp_default): vol.In(temp),
        }))

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            data = dict(entry.data)
            pin = user_input.get(CONF_PASSWORD, "")
            if user_input.get("remove_pin") and not pin:
                data.pop(CONF_PASSWORD, None)
            elif pin and not user_input.get("remove_pin"):
                try:
                    client = ReefClient(async_get_clientsession(self.hass), data[CONF_HOST], pin)
                    await client.authenticate(validate=True)
                    data[CONF_PASSWORD] = pin
                except AuthError as err:
                    errors["base"] = err.reason
            else:
                errors["base"] = "choose_pin"
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(step_id="reconfigure", data_schema=vol.Schema({
            vol.Optional(CONF_PASSWORD): PIN_FIELD,
            vol.Optional("remove_pin", default=False): bool,
        }), errors=errors)

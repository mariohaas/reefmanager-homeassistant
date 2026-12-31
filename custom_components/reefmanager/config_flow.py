# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Configure the ReefManager and select optional measurement ports."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ReefClient, validate_host, DIAGNOSTICS, ENDPOINTS
from .const import CONF_KH_PORT, CONF_TEMP_PORT, DEVICE_NAME, DOMAIN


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
                data = await ReefClient(async_get_clientsession(self.hass), host).read_all(
                    ENDPOINTS + DIAGNOSTICS
                )
                if not any(data.get(k) is not None for k in ("ph", "containers", "temperature")):
                    errors["base"] = "cannot_connect"
                else:
                    self._host = host
                    self._containers = data["containers"] or {}
                    self._controls = (data["temperature"] or {}).get("controls", [])
                    self._name = (data["device"] or {}).get("name") or DEVICE_NAME
                    return await self.async_step_ports()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str}),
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
                CONF_KH_PORT: int(user_input[CONF_KH_PORT]) if user_input[CONF_KH_PORT] != "none" else None,
                CONF_TEMP_PORT: int(user_input[CONF_TEMP_PORT]) if user_input[CONF_TEMP_PORT] != "none" else None,
            })
        return self.async_show_form(step_id="ports", data_schema=vol.Schema({
            vol.Required(CONF_KH_PORT, default=kh_default): vol.In(kh),
            vol.Required(CONF_TEMP_PORT, default=temp_default): vol.In(temp),
        }))

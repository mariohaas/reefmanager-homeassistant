# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Opt-in manufacturer listing check. No downloads or installations."""
from datetime import timedelta

from aiohttp import ClientError, ClientTimeout
from homeassistant.components.update import UpdateEntity
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .diagnostics_data import latest_firmware

SCAN_INTERVAL = timedelta(hours=12)
URL = "https://reefmanager.eu/Firmwares/ReefManager_Firmware_Spiffs/"


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Firmware(entry)], True)


class Firmware(UpdateEntity):
    _attr_entity_registry_enabled_default = False
    _attr_has_entity_name = True
    _attr_name = "Firmware (Herstellerabfrage)"
    _attr_should_poll = True
    _attr_available = False

    def __init__(self, entry):
        self.coordinator = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_firmware_update"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_update(self):
        self._attr_available = False
        data = self.coordinator.data
        version = (data.get("health") or {}).get("firmware") or (data.get("device") or {}).get("firmware_version")
        if not version:
            return
        try:
            async with async_get_clientsession(self.hass).get(
                URL, allow_redirects=False, timeout=ClientTimeout(total=12)
            ) as response:
                if response.status != 200:
                    return
                html = await response.text()
        except (ClientError, TimeoutError, UnicodeError):
            return
        self._attr_installed_version = version
        self._attr_latest_version = latest_firmware(version, html)
        self._attr_available = self._attr_latest_version is not None

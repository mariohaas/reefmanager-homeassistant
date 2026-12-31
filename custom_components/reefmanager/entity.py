# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Common device identity for all ReefManager entities."""
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEVICE_NAME, DOMAIN


class ReefEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key, label):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_name = label
        self._attr_suggested_object_id = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.entry.title or DEVICE_NAME,
            manufacturer="ReefManager",
            model="ReefManager",
            sw_version=(coordinator.data.get("device") or {}).get("firmware_version"),
            configuration_url=f"http://{coordinator.host}/",
        )

    @property
    def suggested_object_id(self):
        return self._attr_suggested_object_id

# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Common device identity for all ReefManager entities."""
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEVICE_NAME, DOMAIN
from .devices import descriptor, group_for


def device_info(coordinator, key):
    entry = coordinator.entry
    group = group_for(key, coordinator.kh_port)
    ident, name, model = descriptor(entry.entry_id, entry.title or DEVICE_NAME, group,
                                    coordinator.known_ports, coordinator.data.get("overview"))
    identifiers = {(DOMAIN, ident)}
    if group == "root":
        return DeviceInfo(identifiers=identifiers, name=name, manufacturer=DEVICE_NAME, model=model,
                          configuration_url=f"http://{coordinator.host}/",
                          sw_version=(coordinator.data.get("device") or {}).get("firmware_version"))
    if hasattr(dr, "ChildDeviceInfo"):
        return dr.ChildDeviceInfo(identifiers=identifiers, name=name,
                                  parent_device_id=coordinator.device_ids["root"])
    return DeviceInfo(identifiers=identifiers, name=name, manufacturer=DEVICE_NAME, model=model,
                      via_device=(DOMAIN, entry.entry_id))


def register_controller(hass, coordinator):
    # The parent must exist before HA sets up child platforms in parallel.
    registry = dr.async_get(hass)
    coordinator.device_ids = {}
    registered = {}

    @callback
    def sync_devices():
        ports = set(coordinator.known_ports) | set(coordinator.data.get("overview") or {})
        if coordinator.kh_port is not None:
            ports.add(coordinator.kh_port)
        keys = ["verfuegbar", "firmware", "ph", "temperatur"]
        keys.extend(f"container_{port}" for port in sorted(ports))
        for key in keys:
            group = group_for(key, coordinator.kh_port)
            if group.startswith("port_") and group in registered and coordinator.data.get("overview") is None:
                continue
            info = device_info(coordinator, key)
            if registered.get(group) == info:
                continue
            entry_id = coordinator.entry.entry_id
            if group != "root" and hasattr(dr, "ChildDeviceInfo"):
                device = registry.async_get_or_create_child_from_info(
                    config_entry_id=entry_id, device_info=info)
            elif hasattr(registry, "async_get_or_create_from_info"):
                device = registry.async_get_or_create_from_info(
                    config_entry_id=entry_id, device_info=info)
            else:
                device = registry.async_get_or_create(config_entry_id=entry_id, **info)
            coordinator.device_ids[group] = device.id
            registered[group] = info

    sync_devices()
    coordinator.entry.async_on_unload(coordinator.async_add_listener(sync_devices))


class ReefEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key, label):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_name = label
        self._attr_suggested_object_id = key
        self._attr_device_info = device_info(coordinator, key)

    @property
    def suggested_object_id(self):
        return self._attr_suggested_object_id

# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Connectivity is not a proxy for measurement validity."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory
from homeassistant.core import callback

from .entity import ReefEntity
from .extra_entities import container_binary, extra_binaries, FieldBinary


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([Connectivity(coordinator), *extra_binaries(coordinator)])
    added = set()
    pump_ports = set()

    @callback
    def add_new_ports():
        entities = []
        for port, name in coordinator.known_ports.items():
            if port not in added:
                entities.append(container_binary(coordinator, port, name))
                added.add(port)
                entities.append(FieldBinary(coordinator, f"container_{port}_warning", f"{name} Füllstandswarnung",
                                            ("containers", port, "warning"), device_class=BinarySensorDeviceClass.PROBLEM))
        for port, row in (coordinator.data.get("overview") or {}).items():
            if port in pump_ports:
                continue
            pump_ports.add(port)
            entities.append(FieldBinary(coordinator, f"pump_{port}_paused", f"{row['name']} Dosierpause",
                                        ("plans", port, "paused")))
            for field, label, cls in (("running", "Pumpe läuft", BinarySensorDeviceClass.RUNNING),
                                      ("crash", "Pumpenstörung", BinarySensorDeviceClass.PROBLEM)):
                entities.append(FieldBinary(coordinator, f"pump_{port}_{field}", f"{row['name']} {label}",
                                            ("overview", port, field), device_class=cls))
        if entities:
            async_add_entities(entities)

    add_new_ports()
    entry.async_on_unload(coordinator.async_add_listener(add_new_ports))


class Connectivity(ReefEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "verfuegbar", "Verfügbarkeit")

    @property
    def available(self):
        return self.coordinator.data is not None

    @property
    def is_on(self):
        return self.coordinator.last_update_success and self.coordinator.data["online"]

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        return {"reefmanager_devices": dict(self.coordinator.device_ids), "api_errors": data["errors"], "kh_data_valid": data["kh_valid"], "all_endpoints_valid": not data["errors"] and all(data.get(k) is not None for k in ("ph", "containers", "temperature", "device", "network", "ui", "ph_history", "temperature_history"))}

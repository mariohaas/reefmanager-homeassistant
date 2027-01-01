# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Common discovery and state for pump controls."""
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .entity import ReefEntity


def setup_pumps(entry, add, *classes):
    coordinator = entry.runtime_data
    added = set()

    @callback
    def discover():
        new = []
        from types import SimpleNamespace
        pumps = coordinator.data.get("pumps") or {}
        for port, row in (coordinator.data.get("overview") or {}).items():
            pump = pumps.get(port) or SimpleNamespace(port=port, name=row["name"])
            if port not in added:
                new.extend(cls(coordinator, pump) for cls in classes)
                added.add(port)
        if new:
            add(new)

    discover()
    entry.async_on_unload(coordinator.async_add_listener(discover))


class PumpEntity(ReefEntity):
    _attr_entity_registry_enabled_default = True

    def __init__(self, coordinator, pump):
        super().__init__(coordinator, f"pump_{pump.port}_{self.key}", f"{pump.name} {self.label}")
        self.port = pump.port
        self.original_name = pump.name

    @property
    def pump(self):
        return (self.coordinator.data.get("pumps") or {}).get(self.port)

    @property
    def controls(self):
        return self.coordinator.controls

    @property
    def available(self):
        return super().available and self.pump is not None and self.pump.name == self.original_name

    async def execute(self, command, *args):
        if not self.available:
            raise HomeAssistantError("Pumpe nicht verfügbar")
        try:
            await command(*args)
        except (ValueError, RuntimeError) as err:
            raise HomeAssistantError(str(err)) from err
        finally:
            self.coordinator.async_update_listeners()

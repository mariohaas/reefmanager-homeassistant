# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Input boxes for manual dosing and container correction."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfVolume
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

from homeassistant.core import callback

from .entity import ReefEntity
from .pump_entity import PumpEntity, setup_pumps


async def async_setup_entry(hass, entry, async_add_entities):
    setup_pumps(entry, async_add_entities, ManualAmount)
    coordinator = entry.runtime_data
    added = set()

    @callback
    def add_ports():
        new = []
        for port, name in coordinator.known_ports.items():
            if port not in added:
                new.append(Remaining(coordinator, port, name))
                added.add(port)
        if new:
            async_add_entities(new)

    add_ports()
    entry.async_on_unload(coordinator.async_add_listener(add_ports))


class VolumeInput(PumpEntity, NumberEntity):
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfVolume.MILLILITERS
    _attr_native_min_value = 0


class ManualAmount(VolumeInput):
    _attr_native_step = 0.1
    key = "manual_ml"
    label = "Manuelle Dosiermenge"
    _cancel_expiry = None

    def _cancel_timer(self):
        if self._cancel_expiry:
            self._cancel_expiry()
            self._cancel_expiry = None

    async def async_will_remove_from_hass(self):
        self._cancel_timer()
        self.controls.pending.pop(self.port, None)
        await super().async_will_remove_from_hass()

    @property
    def native_max_value(self):
        return (self.pump.max_manual_ml or 0) if self.pump else 0

    @property
    def native_value(self):
        return self.controls.amount(self.port)

    async def async_set_native_value(self, value):
        if not self.available:
            raise HomeAssistantError("Pumpe nicht verfügbar")
        self._cancel_timer()
        try:
            if value == 0:
                self.controls.pending.pop(self.port, None)
            else:
                self.controls.prepare(self.pump, value)

                async def expire(_now):
                    self._cancel_expiry = None
                    self.controls.amount(self.port)
                    self.coordinator.async_update_listeners()

                self._cancel_expiry = async_call_later(self.hass, 60, expire)
        except (ValueError, RuntimeError) as err:
            raise HomeAssistantError(str(err)) from err
        finally:
            self.coordinator.async_update_listeners()


class Remaining(ReefEntity, NumberEntity):
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfVolume.MILLILITERS
    _attr_native_min_value = 0
    _attr_native_step = 0.1
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, port, name):
        super().__init__(coordinator, f"container_{port}_correct", f"{name} Füllstand korrigieren")
        self.port = port
        self.original_name = name

    @property
    def item(self):
        return (self.coordinator.data.get("containers") or {}).get(self.port) or {}

    @property
    def available(self):
        return (super().available and self.item.get("name") == self.original_name
                and self.native_value is not None)

    @property
    def native_max_value(self):
        return self.item.get("max") or 0

    @property
    def native_value(self):
        return self.item.get("current")

    async def async_set_native_value(self, value):
        if not self.available:
            raise HomeAssistantError("Kanister nicht verfügbar")
        try:
            await self.coordinator.correct_level(self.port, self.item, value)
        except (ValueError, RuntimeError) as err:
            raise HomeAssistantError(str(err)) from err

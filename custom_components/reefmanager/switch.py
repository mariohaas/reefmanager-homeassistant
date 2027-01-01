# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Pump schedule controls."""
from homeassistant.components.switch import SwitchEntity

from .pump_entity import PumpEntity, setup_pumps


async def async_setup_entry(hass, entry, async_add_entities):
    setup_pumps(entry, async_add_entities, PumpEnabled)


class PumpEnabled(PumpEntity, SwitchEntity):
    key = "enabled"
    label = "Dosierprogramm"
    _attr_icon = "mdi:pump"

    @property
    def is_on(self):
        return not self.pump.paused if self.pump and type(self.pump.paused) is bool else None

    async def async_turn_on(self, **kwargs):
        await self.execute(self.controls.set_paused, self.pump, False)

    async def async_turn_off(self, **kwargs):
        await self.execute(self.controls.set_paused, self.pump, True)

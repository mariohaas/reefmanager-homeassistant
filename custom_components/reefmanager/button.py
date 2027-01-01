# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""A manual dose always requires a separate press."""
from homeassistant.components.button import ButtonEntity

from .pump_entity import PumpEntity, setup_pumps


async def async_setup_entry(hass, entry, async_add_entities):
    setup_pumps(entry, async_add_entities, DoseNow, StartPause, Resume)


class DoseNow(PumpEntity, ButtonEntity):
    key = "dose_now"
    label = "Jetzt dosieren"
    _attr_icon = "mdi:eyedropper"

    @property
    def available(self):
        return super().available and self.controls.amount(self.port) > 0

    async def async_press(self):
        await self.execute(self.controls.dose_now, self.port)


class StartPause(PumpEntity, ButtonEntity):
    key = "start_pause"
    label = "Pause starten"
    _attr_icon = "mdi:pause"

    async def async_press(self):
        await self.execute(self.controls.start_pause, self.pump)


class Resume(PumpEntity, ButtonEntity):
    key = "resume"
    label = "Pause beenden"
    _attr_icon = "mdi:play"

    @property
    def available(self):
        return super().available and self.pump.paused

    async def async_press(self):
        await self.execute(self.controls.set_paused, self.pump, 0)

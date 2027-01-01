# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Use an explicit end time for the firmware's timed pause."""
from datetime import datetime, timezone

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.exceptions import HomeAssistantError

from .pump_entity import PumpEntity, setup_pumps


async def async_setup_entry(hass, entry, async_add_entities):
    setup_pumps(entry, async_add_entities, PauseUntil)


class PauseUntil(PumpEntity, DateTimeEntity):
    key = "pause_until"
    label = "Pausenende wählen"
    _attr_icon = "mdi:pause-circle"

    @property
    def native_value(self):
        if self.pump and (target := self.controls.pause_target(self.pump)):
            return datetime.fromtimestamp(target, timezone.utc)
        if self.pump and self.pump.paused:
            return datetime.fromtimestamp(self.pump.until, timezone.utc)
        return None

    async def async_set_value(self, value):
        if value.tzinfo is None or value.timestamp() <= 0:
            raise HomeAssistantError("Bitte einen zukünftigen Zeitpunkt wählen")
        if not self.available:
            raise HomeAssistantError("Pumpe nicht verfügbar")
        try:
            self.controls.prepare_pause(self.pump, int(value.timestamp()))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        finally:
            self.coordinator.async_update_listeners()

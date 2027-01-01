# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Retire obsolete entities and remove the former controller PIN."""
import re

from homeassistant.const import CONF_PASSWORD
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN


RETIRED = {
    "sensor": r"container_\d+_(level_change|status)|pump_\d+_duration",
    "binary_sensor": r"pump_\d+_running",
    "number": r"pump_\d+_manual_ml|container_\d+_correct",
    "datetime": r"pump_\d+_pause_until",
    "button": r"pump_\d+_(dose_now|resume|start_pause)",
    "switch": r"pump_\d+_enabled",
}


def migrate_entities(hass, entry):
    if CONF_PASSWORD in entry.data:
        data = dict(entry.data)
        data.pop(CONF_PASSWORD)
        hass.config_entries.async_update_entry(entry, data=data)
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        if item.platform != DOMAIN or not item.unique_id.startswith(prefix):
            continue
        pattern = RETIRED.get(item.entity_id.partition(".")[0])
        if pattern and re.fullmatch(pattern, item.unique_id[len(prefix):]):
            registry.async_remove(item.entity_id)

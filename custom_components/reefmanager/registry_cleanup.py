# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Migrate only ReefManager entities whose defaults changed in beta 3."""
import re

from homeassistant.helpers import entity_registry as er

from .const import DOMAIN


def migrate_entities(hass, entry):
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        if item.platform != DOMAIN or not item.unique_id.startswith(prefix):
            continue
        key = item.unique_id[len(prefix):]
        domain = item.entity_id.partition(".")[0]
        if ((domain == "sensor" and re.fullmatch(r"container_\d+_(level_change|status)|pump_\d+_duration", key))
                or (domain == "binary_sensor" and re.fullmatch(r"pump_\d+_running", key))):
            registry.async_remove(item.entity_id)
        elif (item.disabled_by == er.RegistryEntryDisabler.INTEGRATION
              and domain in ("number", "button", "datetime")
              and re.fullmatch(r"pump_\d+_(manual_ml|dose_now|resume|pause_until)", key)):
            registry.async_update_entity(item.entity_id, disabled_by=None)

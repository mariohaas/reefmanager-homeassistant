# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""ReefManager: local monitoring and optional controls."""
import logging

from homeassistant.const import Platform

from .coordinator import ReefCoordinator
from .entity import register_controller
from .registry_cleanup import migrate_entities

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.BUTTON, Platform.DATETIME, Platform.UPDATE]


async def async_setup(hass, config):
    """Expose the optional card without blocking sensor setup on UI errors."""
    if "http" in hass.config.components:
        try:
            from .dashboard import async_setup_card

            await async_setup_card(hass)
        except Exception:
            logging.getLogger(__name__).exception("Could not register ReefManager dashboard card")
    return True


async def async_setup_entry(hass, entry):
    coordinator = ReefCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    register_controller(hass, coordinator)
    migrate_entities(hass, entry)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start_polling()
    return True


async def async_unload_entry(hass, entry):
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.stop_polling()
    return ok

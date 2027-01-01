# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Serve the bundled dashboard module and migrate stock UI resources."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

_LOGGER = logging.getLogger(__name__)
FILE = "reefmanager-overview-card.js"
URL = f"/reefmanager/{FILE}"
LEGACY = f"/local/{FILE}"
STOCK = {
    "a047485f9e69879e25a2509f4a5cbd7cd9da9cae875ac4266418230cb0175102",
    "2ce63fd6a000a883b45974615727189c1345fa9a35969ea5c3c4e159ef93b27b",
    "005d9c02d451290e8bafeb6c1718652d0438499f9ee0065117dc4555870fd6d5",
    "cbf823c6252fbde3b2fee3691671790cb9376a038403fd6be9b7eeff8dcd0407",
}


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stock(path):
    return path.is_file() and not path.is_symlink() and _digest(path) in STOCK


async def sync_resource(hass, resources, target):
    """Update an existing UI module only. Respect removal and custom copies."""
    await resources.async_get_info()
    matches = [
        item for item in resources.async_items()
        if item["url"].partition("?")[0] in (LEGACY, URL)
    ]
    if len(matches) != 1:
        if matches:
            _LOGGER.warning("Multiple ReefManager resources found. Keep only %s", target)
        return
    item = matches[0]
    if item.get("type") != "module" or item["url"] == target:
        return
    if item["url"].partition("?")[0] == LEGACY:
        path = Path(hass.config.path("www", FILE))
        if not await hass.async_add_executor_job(_stock, path):
            _LOGGER.warning("Local card missing or modified, leaving resource unchanged. Bundled URL: %s", target)
            return
    await resources.async_update_item(item["id"], {"url": target})


async def async_setup_card(hass):
    """Register once per HA startup, independent of the number of devices."""
    from homeassistant.components.http import StaticPathConfig
    from homeassistant.components.lovelace import LOVELACE_DATA
    from homeassistant.components.lovelace.resources import ResourceStorageCollection

    path = Path(__file__).with_name(FILE)
    digest = await hass.async_add_executor_job(_digest, path)
    await hass.http.async_register_static_paths([StaticPathConfig(URL, str(path), False)])
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace and isinstance(lovelace.resources, ResourceStorageCollection):
        await sync_resource(hass, lovelace.resources, f"{URL}?v={digest[:16]}")

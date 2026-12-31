# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Offline checks for the optional Lovelace resource migration."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components" / "reefmanager"
spec = importlib.util.spec_from_file_location("dashboard", PACKAGE / "dashboard.py")
card = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card)


class ResourceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.local = Path(tmp.name) / card.FILE
        self.hass = Mock()
        self.hass.config.path.return_value = str(self.local)
        self.hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, arg: fn(arg))
        self.resources = Mock()
        self.resources.async_get_info = AsyncMock()
        self.resources.async_update_item = AsyncMock()
        self.item = {"id": "abc", "type": "module", "url": card.LEGACY + "?v=0.4.0-beta.1"}
        self.resources.async_items.return_value = [self.item]
        self.target = card.URL + "?v=new"

    async def sync(self):
        await card.sync_resource(self.hass, self.resources, self.target)

    async def test_stock_migration_preserves_file(self):
        data = (ROOT / "www" / card.FILE).read_bytes()
        self.local.write_bytes(data)
        await self.sync()
        self.resources.async_update_item.assert_awaited_once_with("abc", {"url": self.target})
        self.assertEqual(self.local.read_bytes(), data)

    async def test_custom_file(self):
        self.local.write_text("custom")
        await self.sync()
        self.resources.async_update_item.assert_not_awaited()

    async def test_version_change(self):
        self.item["url"] = card.URL + "?v=old"
        await self.sync()
        self.resources.async_update_item.assert_awaited_once_with("abc", {"url": self.target})

    async def test_idempotent(self):
        self.item["url"] = self.target
        await self.sync()
        self.resources.async_update_item.assert_not_awaited()

    async def test_no_creation_or_duplicates(self):
        for items in ([], [self.item, self.item], [dict(self.item, url="/other.js")]):
            self.resources.async_items.return_value = items
            await self.sync()
        self.resources.async_update_item.assert_not_awaited()

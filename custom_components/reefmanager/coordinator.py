# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Coordinate one read per endpoint per minute, with local persisted accounting."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import time

from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import ReefClient, ENDPOINTS, DIAGNOSTICS, SLOW_HISTORY, SLOW_UI
from .const import DOMAIN, CONF_KH_PORT, CONF_TEMP_PORT
from .journal import LevelJournal
from .model import Ledger, day_start, select_temperature

_LOGGER = logging.getLogger(__name__)


class ReefCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        # Wall-clock schedule below, not a phase-shifted 60-second interval.
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=None)
        self.entry = entry
        self.host = entry.data[CONF_HOST]
        self.kh_port = entry.data.get(CONF_KH_PORT)
        self.temperature_port = entry.data.get(CONF_TEMP_PORT)
        self.client = ReefClient(async_get_clientsession(hass), self.host)
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.ledger = Ledger()
        self.levels = LevelJournal()
        self.known_ports: dict[int, str] = {}
        self._dirty = False
        self._lock = asyncio.Lock()
        self._last_minute = None
        self._unsub = None
        self._stopping = False
        self._slow = {}
        self._due = {}

    async def _async_setup(self):
        saved = await self.store.async_load()
        if isinstance(saved, dict):
            if self.kh_port is not None and saved.get("ledger_port") == self.kh_port:
                try:
                    self.ledger = Ledger(saved["ledger"])
                except (KeyError, TypeError, ValueError):
                    _LOGGER.warning("Invalid stored consumption ledger; starting new accounting")
            self.levels = LevelJournal(saved.get("level_history"))
            self.known_ports = {int(k): str(v) for k, v in saved.get("ports", {}).items()}

    def start_polling(self):
        self._unsub = async_track_utc_time_change(self.hass, self._minute_tick, second=0)

    async def _minute_tick(self, _now):
        if not self._stopping:
            await self.async_refresh()

    async def stop_polling(self):
        self._stopping = True
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        async with self._lock:
            if self._dirty:
                await self._save()

    async def _save(self):
        await self.store.async_save({
            "ledger": self.ledger.dump(),
            "level_history": self.levels.dump(),
            "ports": {str(k): v for k, v in self.known_ports.items()},
            "ledger_port": self.kh_port,
        })
        self._dirty = False

    async def _slow_data(self, data, started):
        # Cache only successful responses until the next due read. On a failed
        # read, remove cached data rather than presenting it as fresh.
        for group, seconds in ((SLOW_HISTORY, 600), (SLOW_UI, 3600)):
            ident = group[0][0]
            now_mono = time.monotonic()
            if now_mono >= self._due.get(ident, 0):
                if data["http_ok"] and time.time() - started < 20:
                    self._due[ident] = now_mono + seconds
                    self._slow[ident] = await self.client.read_all(group)
                else:
                    self._slow.pop(ident, None)
            result = self._slow.get(ident)
            for key, _, _ in group:
                data[key] = result.get(key) if result and data["http_ok"] else None
                if result and key in result["errors"]:
                    data["errors"][key] = result["errors"][key]
                if result and key in result["times"]:
                    data["times"][key] = result["times"][key]

    async def _async_update_data(self):
        async with self._lock:
            if self._stopping:
                return self.data
            started = time.time()
            minute = int(started // 60)
            if self._last_minute == minute and self.data is not None:
                return self.data  # no duplicate requests if manually refreshed in the same minute
            self._last_minute = minute
            data = await self.client.read_all(ENDPOINTS + DIAGNOSTICS)
            await self._slow_data(data, started)
            now = time.time()
            data["temperature"] = select_temperature(data["temperature"], self.temperature_port)
            containers = data["containers"]
            sample_at = data["times"].get("containers", now)
            if self.levels.observe(sample_at, containers, self.known_ports):
                self._dirty = True
            if containers is not None:
                for port, item in containers.items():
                    if self.known_ports.get(port) != item["name"]:
                        self.known_ports[port] = item["name"]
                        self._dirty = True
            kh = containers.get(self.kh_port) if containers is not None else None
            # The user selects the KH port at setup. Do not count changes
            # when the vessel's name changes (possible port reassignment).
            if kh is not None and getattr(self, "_last_kh_name", kh["name"]) != kh["name"]:
                self.ledger.observe(sample_at, None)
            if kh is not None:
                self._last_kh_name = kh["name"]
            if self.kh_port is not None and self.ledger.observe(sample_at, kh):
                self._dirty = True

            for kind in ("ph", "temperature"):
                history = data.get(f"{kind}_history")
                last = history["latest"] if history else None
                data[f"{kind}_history_fresh"] = (0 <= now-last[0] <= 1800) if last else None
            data["online"] = bool(data["http_ok"])
            local_now = dt_util.as_local(datetime.fromtimestamp(now, timezone.utc))
            data["today"] = self.ledger.period(day_start(local_now), now)
            data["rolling"] = self.ledger.period(now - 86400, now)
            data["total"] = self.ledger.total
            data["last_dose"] = self.ledger.events[-1] if self.ledger.events else None
            data["kh_valid"] = kh is not None and kh.get("current") is not None
            if self._dirty:
                await self._save()
            return data

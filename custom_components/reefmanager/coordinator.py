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

from .api import ReefClient, ENDPOINTS, DIAGNOSTICS, SYSTEM, SLOW_HISTORY, SLOW_UI
from .const import DOMAIN, CONF_KH_PORT, CONF_TEMP_PORT
from .api import PUMP_HISTORY
from .pumps import schedule
from .diagnostics_data import level_status
from .model import DoseLedger, daily_period, select_temperature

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
        self.ledger = DoseLedger()
        self.known_ports: dict[int, str] = {}
        self._dirty = False
        self._lock = asyncio.Lock()
        self._doses = {}
        self._dose_errors = {}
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
                    self.ledger = DoseLedger(saved["ledger"])
                except (KeyError, TypeError, ValueError):
                    _LOGGER.warning("Invalid stored consumption ledger; starting new accounting")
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
            "ports": {str(k): v for k, v in self.known_ports.items()},
            "ledger_port": self.kh_port,
        })
        self._dirty = False

    async def _slow_data(self, data, started):
        # Cache only successful responses until the next due read. On a failed
        # read, remove cached data rather than presenting it as fresh.
        for group, seconds in ((SYSTEM, 300), (SLOW_HISTORY, 600), (SLOW_UI, 3600)):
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
            data["doses"] = {}
            await self._pump_history(data, started, kh_only=True)
            await self.client.complete_status(data, data.get("overview") or {}, time.monotonic() + 12)
            await self._slow_data(data, started)
            await self._pump_history(data, started, kh_only=False)
            now = time.time()
            local_now = dt_util.as_local(datetime.fromtimestamp(now, timezone.utc))
            stamp, _ = self._doses.get(self.kh_port, (0, None))
            if now - stamp >= 150:
                data["doses"].pop(self.kh_port, None)
            self._pump_data(data, local_now)
            data["temperature"] = select_temperature(data["temperature"], self.temperature_port)
            containers = data["containers"]
            if containers is not None:
                for port, item in containers.items():
                    item["level_status"] = level_status(item)
                    item["warning"] = item["level_status"] != "Bereit" if item["level_status"] else None
                    if self.known_ports.get(port) != item["name"]:
                        self.known_ports[port] = item["name"]
                        self._dirty = True
            kh = containers.get(self.kh_port) if containers is not None else None
            # Account only device-confirmed doses, never also the container loss.
            stamp, records = self._doses.get(self.kh_port, (0, None))
            if records is not None and self.kh_port in data["doses"]:
                local_sample = dt_util.as_local(datetime.fromtimestamp(stamp, timezone.utc))
                if self.ledger.observe_history(stamp, local_sample, records):
                    self._dirty = True

            for kind in ("ph", "temperature"):
                history = data.get(f"{kind}_history")
                last = history["latest"] if history else None
                data[f"{kind}_history_fresh"] = (0 <= now-last[0] <= 1800) if last else None
            data["online"] = bool(data["http_ok"])
            data["today"] = daily_period(data["amounts"].get(self.kh_port, {}), local_now)
            data["rolling"] = self.ledger.period(now - 86400, now)
            if self.kh_port not in data["doses"] or data["today"]["value"] is None:
                data["rolling"].update(value=None, complete=False)
            data["total"] = self.ledger.total
            data["last_dose"] = self.ledger.events[-1] if self.ledger.events else None
            data["kh_valid"] = kh is not None and kh.get("current") is not None
            if self._dirty:
                await self._save()
            return data

    async def _pump_history(self, data, started, kh_only):
        ports = set(data.get("overview") or {}) | set(data.get("pump_status") or {})
        if self.kh_port is not None:
            ports.add(self.kh_port)
        ports = {p for p in ports if (p == self.kh_port) == kh_only}
        for port in sorted(ports, key=lambda p: self._doses.get(p, (0,))[0]):
            stamp, records = self._doses.get(port, (0, None))
            endpoint = PUMP_HISTORY[port]
            key = endpoint[0]
            interval = 55 if port == self.kh_port or records is None else 290
            if time.time() - stamp >= interval and time.time() - started < 20:
                result = await self.client.read_all((endpoint,))
                stamp, records = time.time(), result[key]
                self._doses[port] = stamp, records
                if key in result["errors"]:
                    self._dose_errors[key] = result["errors"][key]
                else:
                    self._dose_errors.pop(key, None)
            if key in self._dose_errors:
                data["errors"][key] = self._dose_errors[key]
            if records is not None and time.time() - stamp < (150 if port == self.kh_port else 360):
                data["doses"][port] = records

    def _pump_data(self, data, now):
        data["plans"] = {}
        data["amounts"] = {}
        for port, row in (data.get("pump_status") or {}).items():
            summary = (data.get("overview") or {}).get(port) or {}
            records = data["doses"].get(port, {})
            if summary.get("crash") is True or records.get("crash") is True:
                row = dict(row, crash=True)
            elif row["crash"] is None:
                row = dict(row, crash=summary.get("crash"))
            data["plans"][port] = schedule(row, now)
        for port, records in data["doses"].items():
            data["amounts"][port] = next(
                (d for d in records.get("days", []) if d["date"] == now.date().isoformat()), {})

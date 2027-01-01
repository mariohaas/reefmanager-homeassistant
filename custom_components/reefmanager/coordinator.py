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
from .api import PUMP_HISTORY, PUMP_STATUS, PUMP_OVERVIEW
from .controls import PumpControls
from .pumps import pump_state, schedule
from .diagnostics_data import level_status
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
        self.controls = PumpControls(self)
        self.controls.lock = self._lock
        self._doses = {}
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
            await self._slow_data(data, started)
            await self._pump_history(data, started)
            self._pump_data(data)
            data["manual_commands"] = (self.data or {}).get("manual_commands", {})
            now = time.time()
            data["temperature"] = select_temperature(data["temperature"], self.temperature_port)
            containers = data["containers"]
            sample_at = data["times"].get("containers", now)
            if self.levels.observe(sample_at, containers, self.known_ports):
                self._dirty = True
            if containers is not None:
                for port, item in containers.items():
                    item["level_status"] = level_status(item)
                    item["warning"] = item["level_status"] != "Bereit" if item["level_status"] else None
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

    async def correct_level(self, port, expected, value):
        from .model import number
        if number(value) is None or not 0 <= value <= expected["max"]:
            raise ValueError("Ungültiger Füllstand")
        if self._stopping or self._lock.locked():
            raise ValueError("Gerät beschäftigt")
        async with self._lock:
            self.controls.pending.pop(port, None)
            actual = await self.client.container(port)
            if any(actual[key] != expected[key] for key in ("name", "current", "max")):
                raise ValueError("Kanisterdaten geändert, bitte erneut prüfen")
            if actual["current"] == value:
                return
            # A correction or an ambiguous timeout must not be counted as KH loss.
            self.levels.previous.pop(port, None)
            if port == self.kh_port:
                self.ledger.observe(time.time(), None)
            updated = await self.client.set_remaining(port, value)
            updated["level_status"] = level_status(updated)
            updated["warning"] = updated["level_status"] != "Bereit" if updated["level_status"] else None
            self.data["containers"][port] = updated
            self._pump_data(self.data)
            self.levels.previous[port] = time.time(), updated["current"], updated["max"]
            if port == self.kh_port:
                self.ledger.observe(time.time(), updated)
                for key in ("today", "rolling"):
                    self.data[key] = dict(self.data[key], value=None, complete=False)
            self.async_update_listeners()

    async def _pump_history(self, data, started):
        ports = data.get("pump_status") or {}
        data["doses"] = {}
        for port in sorted(ports, key=lambda p: self._doses.get(p, (0,))[0]):
            stamp, records = self._doses.get(port, (0, None))
            if time.time() - stamp >= 290 and time.time() - started < 20:
                endpoint = PUMP_HISTORY[port]
                result = await self.client.read_all((endpoint,))
                key = endpoint[0]
                stamp, records = time.time(), result[key]
                self._doses[port] = stamp, records
                if key in result["errors"]:
                    data["errors"][key] = result["errors"][key]
            if records is not None and time.time() - stamp < 360:
                data["doses"][port] = records

    def _pump_data(self, data):
        now = dt_util.now()
        data["pumps"] = {}
        data["plans"] = {}
        data["amounts"] = {}
        for port, row in (data.get("pump_status") or {}).items():
            vessel = (data.get("containers") or {}).get(port)
            summary = (data.get("overview") or {}).get(port) or {}
            records = data["doses"].get(port, {})
            if summary.get("crash") is True or records.get("crash") is True:
                row = dict(row, crash=True)
            elif row["crash"] is None:
                row = dict(row, crash=summary.get("crash"))
            pump = pump_state(port, row, vessel, summary, now)
            if pump:
                data["pumps"][port] = pump
            data["plans"][port] = schedule(row, now)
            data["amounts"][port] = next(
                (d for d in records.get("days", []) if d["date"] == now.date().isoformat()), {})
        for port, intent in list(self.controls.pending.items()):
            if intent[0] != data["pumps"].get(port):
                self.controls.pending.pop(port, None)

    async def read_pump(self, port):
        if self._stopping:
            raise ValueError("Integration wird beendet")
        state = await self.client.read_all((ENDPOINTS[1], PUMP_OVERVIEW, PUMP_STATUS))
        row = (state.get("pump_status") or {}).get(port)
        overview = (state.get("overview") or {}).get(port)
        if not row or not overview or overview["name"] != row["name"]:
            raise ValueError("Pumpenstatus nicht bestätigt")
        current = pump_state(port, row, (state.get("containers") or {}).get(port), overview, dt_util.now())
        if not current:
            raise ValueError("Pumpenstatus fehlt")
        return current

    async def set_paused(self, port, until):
        await self.client.set_paused(port, until)
        result = await self.client.read_all((PUMP_STATUS,))
        self.data["pump_status"] = result["pump_status"]
        self._pump_data(self.data)
        pump = self.data["pumps"].get(port)
        if not pump or pump.until != until:
            raise ValueError("Pausenende nicht bestätigt. Bitte am Gerät prüfen.")

    async def dose(self, port, ml):
        from .model import number
        self._doses.pop(port, None)
        self.data.setdefault("manual_commands", {}).pop(port, None)
        response = await self.client.dose(port, ml)
        duration = number(response.get("duration_ms"))
        self.data.setdefault("manual_commands", {})[port] = {
            "accepted": dt_util.now().isoformat(), "amount_ml": ml,
            "duration_s": duration / 1000 if duration is not None and duration > 0 else None}

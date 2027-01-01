# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Allow-listed HTTP client. No redirects or automatic write retries."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import time

from aiohttp import ClientError, ClientTimeout

from .const import TIMEOUT
from .pumps import status, history
from .diagnostics_data import health, logs, overview
from .model import (
    number, parse_containers, parse_ph, parse_temperature, parse_device,
    parse_network, parse_ui, parse_history,
)

ENDPOINTS = (
    ("ph", "/api/ph/live", parse_ph),
    ("containers", "/api/containers", parse_containers),
    ("temperature", "/api/temperature/status", parse_temperature),
)
SYSTEM = (("health", "/api/system/health", health), ("logs", "/api/logs", logs))
PUMP_OVERVIEW = ("overview", "/api/pumps/overview", overview)
PUMP_STATUS = ("pump_status", "/api/pump/status", status)
PUMP_HISTORY = {port: (f"doses_{port}", f"/api/pump/getHistory?port={port}", history)
                for port in range(256)}
DIAGNOSTICS = (
    PUMP_STATUS,
    PUMP_OVERVIEW,
    ("device", "/api/name", parse_device),
    ("network", "/api/network/status", parse_network),
)
SLOW_UI = (("ui", "/api/ui/config", parse_ui),)
SLOW_HISTORY = (
    ("ph_history", "/api/ph/history.bin", lambda body: parse_history(body, "ph")),
    ("temperature_history", "/api/temperature/history.bin", lambda body: parse_history(body, "temperature")),
)
ALL_ENDPOINTS = tuple(PUMP_HISTORY.values()) + SYSTEM + ENDPOINTS + DIAGNOSTICS + SLOW_UI + SLOW_HISTORY


def validate_host(host: str) -> str:
    address = ipaddress.IPv4Address(host.strip())
    if not any(address in ipaddress.IPv4Network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Private local IPv4 address required")
    return str(address)


class ReefClient:
    def __init__(self, session, host: str):
        self.session = session
        self.host = validate_host(host)
        self.blocked = {}

    async def read_all(self, group=ENDPOINTS) -> dict:
        if any(endpoint not in ALL_ENDPOINTS for endpoint in group):
            raise ValueError("Unapproved endpoint")
        result = {"errors": {}, "times": {}, "http_ok": []}
        # Sequential requests are gentle on the ESP. pH first.
        for key, path, parser in group:
            result[key] = None
            if key in self.blocked:
                result["errors"][key] = self.blocked[key]
                continue
            binary = key.endswith("_history") or key == "logs"
            try:
                async with self.session.get(
                    f"http://{self.host}{path}",
                    headers={"Accept": "text/plain" if key == "logs" else "application/octet-stream" if binary else "application/json"},
                    allow_redirects=False, timeout=ClientTimeout(total=TIMEOUT),
                ) as response:
                    if response.status != 200:
                        result["errors"][key] = f"HTTP {response.status}"
                        if response.status in (401, 403):
                            self.blocked[key] = result["errors"][key]
                        continue
                    result["http_ok"].append(key)
                    body = await response.read()
                    if len(body) > 262144:
                        raise ValueError("Response too large")
                    result[key] = parser(body if binary else json.loads(body))
                    result["times"][key] = time.time()
            except (ClientError, asyncio.TimeoutError, ValueError, UnicodeError) as err:
                result["errors"][key] = type(err).__name__
        return result

    async def _post(self, path, payload):
        if type(payload.get("port")) is not int or payload["port"] not in PUMP_HISTORY:
            raise ValueError("Ungültiger Port")
        if path not in {"/api/containers/action", "/api/pump/setPause", "/api/pump/startDoseAmount"} or path in self.blocked:
            raise ValueError("Geräteaktion gesperrt")
        try:
            async with self.session.post(
                f"http://{self.host}{path}", json=payload, allow_redirects=False,
                timeout=ClientTimeout(total=TIMEOUT),
            ) as response:
                if response.status in (401, 403):
                    self.blocked[path] = response.status
                if not 200 <= response.status < 300:
                    raise ValueError(f"Geräteaktion nicht bestätigt (HTTP {response.status})")
                body = await response.read()
                if path.startswith("/api/pump/"):
                    if not body.lstrip().startswith(b"{"):
                        raise ValueError("Pumpenaktion unbestätigt. Gerät prüfen.")
                    answer = json.loads(body)
                    if answer.get("status") != "success":
                        raise ValueError("Pumpenaktion nicht bestätigt. Gerät prüfen.")
                    return answer
                if body.lstrip().startswith(b"<"):
                    raise ValueError("Unerwartete Geräteantwort")
                if body.lstrip().startswith(b"{"):
                    data = json.loads(body)
                    if data.get("success") is False or data.get("error"):
                        raise ValueError("Geräteaktion abgelehnt")
        except (ClientError, TimeoutError) as err:
            raise ValueError("Ergebnis unklar. Vor weiterer Aktion am Gerät prüfen.") from err

    async def container(self, port):
        result = await self.read_all((ENDPOINTS[1],))
        item = (result.get("containers") or {}).get(port)
        if not item or item["current"] is None:
            raise ValueError("Füllstand nicht verfügbar")
        return item

    async def set_remaining(self, port, ml):
        await self._post("/api/containers/action", {"port": port, "action": "set_level", "volume": ml})
        actual = await self.container(port)
        if abs(actual["current"] - ml) > 0.051:
            raise ValueError("Korrektur nicht bestätigt. Bitte am Gerät prüfen.")
        return actual

    async def set_paused(self, port, until):
        if type(until) is not int or (until != 0 and not time.time() < until <= 4294967295):
            raise ValueError("Ungültiges Pausenende")
        await self._post("/api/pump/setPause", {"port": port, "pauseEndTime": until})

    async def dose(self, port, ml):
        if number(ml) is None or ml < 0.1 or ml != round(ml, 1):
            raise ValueError("Ungültige Menge")
        return await self._post("/api/pump/startDoseAmount", {"port": port, "amount": ml})

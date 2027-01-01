# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Allow-listed HTTP client. No redirects or automatic write retries."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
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
PORT_STATUS = {port: (f"status_{port}", f"/api/pump/status?port={port}", status)
               for port in range(256)}
PUMP_HISTORY = {port: (f"doses_{port}", f"/api/pump/getHistory?port={port}", history)
                for port in range(256)}
DIAGNOSTICS = (
    PUMP_OVERVIEW,
    ("device", "/api/name", parse_device),
    ("network", "/api/network/status", parse_network),
)
SLOW_UI = (("ui", "/api/ui/config", parse_ui),)
SLOW_HISTORY = (
    ("ph_history", "/api/ph/history.bin", lambda body: parse_history(body, "ph")),
    ("temperature_history", "/api/temperature/history.bin", lambda body: parse_history(body, "temperature")),
)
ALL_ENDPOINTS = tuple(PORT_STATUS.values()) + tuple(PUMP_HISTORY.values()) + SYSTEM + ENDPOINTS + DIAGNOSTICS + SLOW_UI + SLOW_HISTORY


def validate_host(host: str) -> str:
    address = ipaddress.IPv4Address(host.strip())
    if not any(address in ipaddress.IPv4Network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Private local IPv4 address required")
    return str(address)


class AuthError(ValueError):
    """Authentication failure with a non-sensitive config-flow reason."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class ReefClient:
    def __init__(self, session, host: str, pin=None):
        self.session = session
        self.host = validate_host(host)
        self._pin = pin
        self._cookies = {}
        self._auth_error = None
        self.blocked = {}
        self._last_request = {}

    async def _auth_request(self, login=False):
        url = f"http://{self.host}/api/auth/" + ("login" if login else "status")
        kwargs = dict(allow_redirects=False, timeout=ClientTimeout(total=TIMEOUT),
                      cookies=dict(self._cookies), headers={"Cache-Control": "no-store"})
        try:
            request = (self.session.post(url, json={"pin": self._pin}, **kwargs)
                       if login else self.session.get(url, **kwargs))
            async with request as response:
                if response.status == 429:
                    raise AuthError("locked", "Geräteanmeldung gesperrt. Bitte später neu konfigurieren.")
                if response.status in (401, 403):
                    raise AuthError("invalid_auth", "Anmeldung abgelehnt. Bitte Geräte-PIN neu konfigurieren.")
                if response.status != 200:
                    raise AuthError("auth_unavailable", "Geräteanmeldung nicht verfügbar.")
                data = json.loads(await response.read())
                if not isinstance(data, dict):
                    raise AuthError("auth_unavailable", "Ungültige Antwort der Geräteanmeldung.")
                # Only replay device cookies on requests to this fixed local host.
                for name, cookie in response.cookies.items():
                    if not cookie["secure"]:
                        self._cookies[name] = cookie.value
                return data
        except AuthError:
            raise
        except (ClientError, TimeoutError, ValueError, UnicodeError):
            raise AuthError("auth_unavailable", "Geräteanmeldung nicht erreichbar.") from None

    async def authenticate(self, *, validate=False):
        if not self._pin:
            return
        if self._auth_error:
            raise AuthError(*self._auth_error)
        if not re.fullmatch(r"[0-9]{4}", self._pin):
            raise AuthError("pin_format", "Die Geräte-PIN muss aus vier Ziffern bestehen.")
        try:
            state = await self._auth_request()
            if state.get("supported") is not True:
                raise AuthError("auth_unavailable", "Gerät unterstützt keine PIN-Anmeldung.")
            if state.get("locked"):
                raise AuthError("locked", "Geräteanmeldung gesperrt. Bitte später neu konfigurieren.")
            if not state.get("enabled"):
                if validate:
                    raise AuthError("auth_disabled", "Der PIN-Schutz am Gerät ist deaktiviert.")
                return
            if state.get("authed") and not validate:
                return
            result = await self._auth_request(login=True)
            if result.get("success") is not True:
                raise AuthError("invalid_auth", "PIN abgelehnt. Bitte ReefManager neu konfigurieren.")
            if not (await self._auth_request()).get("authed"):
                raise AuthError("auth_unavailable", "Gerätesitzung konnte nicht bestätigt werden.")
        except AuthError as err:
            if err.reason in ("locked", "invalid_auth"):
                self._auth_error = (err.reason, str(err))
            raise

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
                if key == "logs":
                    await self.authenticate()
                async with self.session.get(
                    f"http://{self.host}{path}",
                    cookies=dict(self._cookies), headers={"Accept": "text/plain" if key == "logs" else "application/octet-stream" if binary else "application/json"},
                    allow_redirects=False, timeout=ClientTimeout(total=TIMEOUT),
                ) as response:
                    if response.status != 200:
                        result["errors"][key] = f"HTTP {response.status}"
                        if response.status == 403 or (response.status == 401 and not self._pin):
                            self.blocked[key] = result["errors"][key]
                        continue
                    result["http_ok"].append(key)
                    body = await response.read()
                    if len(body) > 262144:
                        raise ValueError("Response too large")
                    payload = body if binary else json.loads(body)
                    if key.startswith("doses_") and isinstance(payload, dict):
                        if "port" in payload and payload["port"] != int(key[6:]):
                            raise ValueError("Wrong history port")
                    result[key] = parser(payload)
                    result["times"][key] = time.time()
            except AuthError as err:
                result["errors"][key] = str(err)
            except (ClientError, asyncio.TimeoutError, ValueError, UnicodeError) as err:
                result["errors"][key] = type(err).__name__
        return result

    async def complete_status(self, data, ports, deadline):
        """Read the status endpoint used by the pump detail page."""
        if "pump_status" in self.blocked:
            data["errors"]["pump_status"] = self.blocked["pump_status"]
            data["pump_status"] = {}
            return
        rows = data.get("pump_status") or {}
        missing = {p for p in ports if p not in rows or rows[p]["until"] is None or rows[p]["slots"] is None}
        for port in sorted(missing, key=lambda p: self._last_request.get(p, 0)):
            if time.monotonic() >= deadline:
                data["errors"]["pump_status"] = "Zeitbudget erreicht"
                break
            self._last_request[port] = time.monotonic()
            endpoint = PORT_STATUS[port]
            result = await self.read_all((endpoint,))
            key = endpoint[0]
            row = (result.get(key) or {}).get(port)
            if row:
                rows[port] = row
            else:
                data["errors"][key] = result["errors"].get(key, "Port fehlt")
                if key in self.blocked:
                    self.blocked["pump_status"] = self.blocked[key]
                    break
        data["pump_status"] = rows

    async def _post(self, path, payload):
        if type(payload.get("port")) is not int or payload["port"] not in PUMP_HISTORY:
            raise ValueError("Ungültiger Port")
        if path not in {"/api/containers/action", "/api/pump/setPause", "/api/pump/startDoseAmount"} or path in self.blocked:
            raise ValueError("Geräteaktion gesperrt")
        await self.authenticate()
        try:
            async with self.session.post(
                f"http://{self.host}{path}", json=payload, cookies=dict(self._cookies), allow_redirects=False,
                timeout=ClientTimeout(total=TIMEOUT),
            ) as response:
                if response.status == 401:
                    self._cookies.clear()
                    raise ValueError("HTTP 401 – Anmeldung erforderlich. ReefManager → Neu konfigurieren → Geräte-PIN prüfen. Befehl nicht wiederholt.")
                if response.status == 403:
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

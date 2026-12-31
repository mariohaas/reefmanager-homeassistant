# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Allow-listed read-only HTTP client. No write methods or redirects."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import time

from aiohttp import ClientError, ClientTimeout

from .const import TIMEOUT
from .model import (
    parse_containers, parse_ph, parse_temperature, parse_device,
    parse_network, parse_ui, parse_history,
)

ENDPOINTS = (
    ("ph", "/api/ph/live", parse_ph),
    ("containers", "/api/containers", parse_containers),
    ("temperature", "/api/temperature/status", parse_temperature),
)
DIAGNOSTICS = (
    ("device", "/api/name", parse_device),
    ("network", "/api/network/status", parse_network),
)
SLOW_UI = (("ui", "/api/ui/config", parse_ui),)
SLOW_HISTORY = (
    ("ph_history", "/api/ph/history.bin", lambda body: parse_history(body, "ph")),
    ("temperature_history", "/api/temperature/history.bin", lambda body: parse_history(body, "temperature")),
)
ALL_ENDPOINTS = ENDPOINTS + DIAGNOSTICS + SLOW_UI + SLOW_HISTORY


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
            binary = key.endswith("_history")
            try:
                async with self.session.get(
                    f"http://{self.host}{path}",
                    headers={"Accept": "application/octet-stream" if binary else "application/json"},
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

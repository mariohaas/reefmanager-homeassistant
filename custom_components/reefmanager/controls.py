# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""One-shot operator intents. Only a verified device adapter may execute them."""
import asyncio
from dataclasses import dataclass
from time import monotonic
from typing import Protocol

from .model import number


@dataclass(frozen=True)
class Pump:
    port: int
    name: str
    capacity: float
    remaining: float
    paused: bool
    max_manual_ml: float


class PumpAdapter(Protocol):
    async def read_pump(self, port: int) -> Pump: ...
    async def set_paused(self, port: int, paused: bool) -> None: ...
    async def dose(self, port: int, ml: float) -> None: ...
    async def set_remaining(self, port: int, ml: float) -> None: ...


def check_volume(pump, ml, *, correction=False):
    capacity, remaining, value = map(number, (pump.capacity, pump.remaining, ml))
    if (capacity is None or capacity <= 0 or value is None or not 0 <= value <= capacity):
        raise ValueError("Ungültige Menge oder Kapazität")
    if correction:
        return
    limit = number(pump.max_manual_ml)
    if (pump.paused is not False or remaining is None or limit is None
            or not 0 < value <= min(limit, remaining) <= capacity or remaining > capacity):
        raise ValueError("Pumpe pausiert oder Dosiermenge nicht zulässig")


class PumpControls:
    """One instance per device. No retries, persisted intents or command queues."""

    def __init__(self, adapter: PumpAdapter, clock=monotonic):
        self.adapter = adapter
        self.clock = clock
        self.pending = {}
        self.lock = asyncio.Lock()

    def amount(self, port):
        intent = self.pending.get(port)
        if intent and self.clock() < intent[2]:
            return intent[1]
        self.pending.pop(port, None)
        return 0

    def prepare(self, pump: Pump, ml: float):
        self.pending.pop(pump.port, None)
        if self.lock.locked():
            raise RuntimeError("Gerät beschäftigt")
        check_volume(pump, ml)
        self.pending[pump.port] = (pump, ml, self.clock() + 60)

    async def _fresh(self, expected):
        actual = await self.adapter.read_pump(expected.port)
        if actual != expected:
            raise ValueError("Pumpendaten geändert, bitte erneut prüfen")
        return actual

    async def dose_now(self, port):
        intent = self.pending.pop(port, None)
        if not intent or self.lock.locked():
            raise ValueError("Menge erneut eingeben")
        pump, ml, expires = intent
        async with self.lock:
            if self.clock() >= expires:
                raise ValueError("Eingabe abgelaufen")
            current = await self._fresh(pump)
            check_volume(current, ml)
            if self.clock() >= expires:
                raise ValueError("Eingabe abgelaufen")
            await self.adapter.dose(port, ml)

    async def set_paused(self, pump, paused):
        self.pending.pop(pump.port, None)
        if self.lock.locked() or type(paused) is not bool:
            raise ValueError("Statusänderung nicht möglich")
        async with self.lock:
            current = await self._fresh(pump)
            if type(current.paused) is not bool:
                raise ValueError("Pumpenstatus unbekannt")
            if current.paused != paused:
                await self.adapter.set_paused(pump.port, paused)

    async def correct(self, pump, ml):
        self.pending.pop(pump.port, None)
        if self.lock.locked():
            raise RuntimeError("Gerät beschäftigt")
        async with self.lock:
            current = await self._fresh(pump)
            check_volume(current, ml, correction=True)
            if current.remaining != ml:
                await self.adapter.set_remaining(pump.port, ml)

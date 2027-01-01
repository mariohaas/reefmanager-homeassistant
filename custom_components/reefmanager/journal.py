# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Per-port observations. Device commands and pump events are separate."""
from .const import MAX_INTERVAL
from .model import number

LIMIT = 25


class LevelJournal:
    def __init__(self, saved=None):
        self.previous = {}
        self.history = {}
        if not isinstance(saved, dict):
            return
        for key, rows in saved.items():
            if not isinstance(key, str) or not key.isascii() or not key.isdigit() or len(key) > 3:
                continue
            if not isinstance(rows, list) or int(key) > 255:
                continue
            clean = []
            for row in rows[-LIMIT:]:
                if not isinstance(row, list) or len(row) != 3:
                    continue
                start, end, delta = map(number, row)
                if (None not in (start, end, delta) and 0 < start < end < 253402300799
                        and end - start <= MAX_INTERVAL and delta and (not clean or clean[-1][1] <= start)):
                    clean.append([start, end, delta])
            if clean:
                self.history[int(key)] = clean

    def dump(self):
        return {str(port): list(rows) for port, rows in self.history.items()}

    def observe(self, ts, containers, known_ports):
        changed = False
        previous = self.previous
        self.previous = {}
        for port, item in (containers or {}).items():
            if known_ports.get(port) != item["name"]:
                changed |= self.history.pop(port, None) is not None
                continue_previous = False
            else:
                continue_previous = port in previous
            current = item["current"]
            if current is None or item["max"] is None:
                continue
            self.previous[port] = ts, current, item["max"]
            if not continue_previous:
                continue
            start, old, capacity = previous[port]
            if ts <= start:
                self.previous[port] = previous[port]
                continue
            if ts - start > MAX_INTERVAL or capacity != item["max"]:
                continue
            delta = round(current - old, 4)
            if delta:
                rows = self.history.setdefault(port, [])
                if rows and start < rows[-1][1]:
                    continue
                rows.append([start, ts, delta])
                del rows[:-LIMIT]
                changed = True
        return changed

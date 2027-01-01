# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Pure parsing and accounting logic, independently testable without HA."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import math
from typing import Any

from .const import HISTORY_SECONDS, MAX_INTERVAL


def number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def optional_bool(value: Any) -> bool | None:
    return value if type(value) is bool else None


def parse_containers(data: Any) -> dict[int, dict]:
    if not isinstance(data, dict) or not isinstance(data.get("containers"), list):
        raise ValueError("Invalid containers response")
    result = {}
    for item in data["containers"]:
        if not isinstance(item, dict):
            continue
        port = item.get("port")
        if type(port) is not int or port < 0 or port > 255:
            continue
        if port in result:
            raise ValueError("Duplicate container port")
        name = item.get("name")
        current, capacity = number(item.get("current")), number(item.get("max"))
        valid = current is not None and capacity is not None and 0 <= current <= capacity and capacity > 0
        result[port] = {
            "name": name.strip()[:100] if isinstance(name, str) and name.strip() else f"Port {port}",
            "current": current if valid else None,
            "max": capacity if capacity is not None and capacity > 0 else None,
            "daily_dose": number(item.get("daily_dose")),
            "days_left": number(item.get("days_left")),
            "alarm_en": optional_bool(item.get("alarm_en")),
            "alarm_th": number(item.get("alarm_th")),
        }
    return result


def parse_ph(data: Any) -> dict:
    if not isinstance(data, dict) or data.get("success") is not True:
        raise ValueError("Invalid pH response")
    ph = number(data.get("ph"))
    if ph is None or not 0 < ph <= 14:
        raise ValueError("Invalid pH value")
    return {"ph": ph, "stable": optional_bool(data.get("isStable")),
            "success": True, "voltage": number(data.get("voltage")),
            "rawADC": number(data.get("rawADC"))}


# Only fields verified in the supplied device response are exposed. A future
# firmware may add configuration fields; never indiscriminately expose secrets.
TEMP_NUMERIC_FIELDS = (
    "port", "minFanSpeed", "maxFanSpeed", "fanMaxDeviation",
    "currentActualFanSpeed", "currentTemp", "targetTemp", "deviation",
    "alarmState", "alarmHighThreshold", "alarmLowThreshold",
    "thermometerPort", "offset",
)


def temperature_row(row: dict) -> dict:
    result = {key: number(row.get(key)) for key in TEMP_NUMERIC_FIELDS if key in row}
    for key in ("fanRunning", "heaterRunning"):
        if key in row:
            result[key] = optional_bool(row[key])
    if "name" in row:
        result["name"] = row["name"] if isinstance(row["name"], str) else None
    for key in ("fanPorts", "heaterPorts"):
        if key in row:
            ports = row[key]
            result[key] = list(ports) if isinstance(ports, list) and all(type(p) is int for p in ports) else None
    return result


def parse_temperature(data: Any) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("controls"), list):
        raise ValueError("Invalid temperature response")
    controls = [temperature_row(row) for row in data["controls"]
                if isinstance(row, dict) and type(row.get("port")) is int
                and 0 <= row["port"] <= 255]
    if len({row["port"] for row in controls}) != len(controls):
        raise ValueError("Duplicate temperature port")
    sensors = data.get("sensors")
    return {
        "controls": controls,
        "sensors": [temperature_row(row) for row in sensors if isinstance(row, dict)] if isinstance(sensors, list) else None,
        "sensor_count": len(sensors) if isinstance(sensors, list) else None,
    }


def select_temperature(data, port):
    """Select only the configured control; never silently use another one."""
    if data is None:
        return None
    control = next((row for row in data["controls"] if row["port"] == port), None)
    temperature = number(control.get("currentTemp")) if control else None
    return {**data, "control": control,
            "currentTemp": temperature if temperature is not None and -5 <= temperature <= 60 else None}


class Ledger:
    """Store observed losses; do not infer missing intervals or count refills."""
    def __init__(self, saved: dict | None = None):
        saved = {"total": 0.0, "events": []} if saved is None else saved
        total = number(saved.get("total"))
        events = saved.get("events")
        if total is None or total < 0 or not isinstance(events, list):
            raise ValueError("Invalid saved KH ledger")
        self.total = total
        self.events = []
        last_t = -1.0
        for row in events:
            if not isinstance(row, dict):
                raise ValueError("Invalid saved KH event")
            t, ml = number(row.get("ts")), number(row.get("ml"))
            if t is None or ml is None or t <= last_t or ml <= 0:
                raise ValueError("Invalid saved KH event")
            self.events.append({"ts": t, "ml": ml})
            last_t = t
        # A restart is a coverage gap, even if the previous baseline was saved.
        self.baseline: tuple[float, float, float] | None = None
        self.coverage_since: float | None = None

    def dump(self) -> dict:
        return {"total": self.total, "events": list(self.events)}

    def observe(self, ts: float, container: dict | None) -> bool:
        """Return True if persistent dose history changed."""
        changed = False
        cutoff = ts - HISTORY_SECONDS
        trimmed = [row for row in self.events if row["ts"] >= cutoff]
        if len(trimmed) != len(self.events):
            self.events = trimmed
            changed = True
        if not container or container.get("current") is None or container.get("max") is None:
            self.baseline = None
            self.coverage_since = None
            return changed
        current, capacity = container["current"], container["max"]
        # Never duplicate an already processed or out-of-order timestamp.
        if self.baseline is not None and ts == self.baseline[0]:
            return changed
        if self.baseline is not None and ts < self.baseline[0]:
            self.baseline = None
            self.coverage_since = None
        if self.baseline is None or ts - self.baseline[0] > MAX_INTERVAL or capacity != self.baseline[2]:
            self.coverage_since = ts
        else:
            loss = round(self.baseline[1] - current, 4)
            if loss > 0:
                # Guard against replay after a clock correction.
                if self.events and ts <= self.events[-1]["ts"]:
                    self.coverage_since = ts
                else:
                    self.total = round(self.total + loss, 4)
                    self.events.append({"ts": ts, "ml": loss})
                    changed = True
        self.baseline = ts, current, capacity
        return changed

    def period(self, start: float, now: float) -> dict:
        observed = round(sum(row["ml"] for row in self.events if start <= row["ts"] <= now), 4)
        complete = (
            self.baseline is not None
            and self.coverage_since is not None
            and self.coverage_since <= start
            and 0 <= now - self.baseline[0] <= MAX_INTERVAL
        )
        return {"value": observed if complete else None, "observed_ml": observed,
                "complete": complete, "coverage_since": self.coverage_since}



def daily_amount(row):
    """Controller total, or both verified components if total is absent."""
    total = number(row.get("total_ml"))
    if total is not None and total >= 0:
        return total
    scheduled, manual = (number(row.get(key)) for key in ("scheduled_ml", "manual_ml"))
    if scheduled is not None and manual is not None and min(scheduled, manual) >= 0:
        return round(scheduled + manual, 4)
    return None


class DoseLedger(Ledger):
    """Persist controller counter high-water marks and bounded increment times.

    Legacy balances are retained, but the first history snapshot is a baseline,
    not a dose: its overlap with previously recorded fill losses is unknowable.
    """
    def __init__(self, saved=None):
        super().__init__(saved)
        state = (saved or {}).get("dose_history")
        self.sample_at = None
        self.sample_day = None
        self.watermarks = {}
        self.first_day = None
        if state is not None:
            self.sample_at = float(state["sample_at"])
            self.sample_day = date.fromisoformat(state["sample_day"])
            self.first_day = date.fromisoformat(state["first_day"])
            self.coverage_since = float(state["coverage_since"])
            self.watermarks = {date.fromisoformat(k): float(v) for k, v in state["watermarks"].items()}
            if not all(math.isfinite(v) and v >= 0 for v in
                       [self.sample_at, self.coverage_since, *self.watermarks.values()]):
                raise ValueError("Invalid dose history ledger")
            # Legacy Ledger validates the event timestamps and amounts.
            for event, original in zip(self.events, saved["events"]):
                if "start" in original:
                    start = number(original["start"])
                    if start is None or not 0 <= start < event["ts"]:
                        raise ValueError("Invalid dose interval")
                    event["start"] = start

    def dump(self):
        result = super().dump()
        if self.sample_at is not None:
            result["dose_history"] = {
                "sample_at": self.sample_at, "sample_day": self.sample_day.isoformat(),
                "first_day": self.first_day.isoformat(), "coverage_since": self.coverage_since,
                "watermarks": {k.isoformat(): v for k, v in self.watermarks.items()},
            }
        return result

    def observe_history(self, stamp, local_sample, records):
        """Count each increment once, even across a restart or missed poll."""
        if records is None:
            return False
        today = local_sample.date()
        if self.sample_at is not None and (stamp <= self.sample_at or today < self.sample_day):
            return False
        days = {date.fromisoformat(row["date"]): daily_amount(row) for row in records["days"]}
        days = {d: v for d, v in days.items() if d <= today and v is not None}
        if today not in days:
            return False  # absence is not a recorded zero
        if self.sample_at is None:
            if self.events and stamp <= self.events[-1]["ts"]:
                return False
            # Never back-count a day whose doses may already be in the old ledger.
            self.first_day = today
            self.coverage_since = stamp
            self.watermarks = {today: days[today]}
        else:
            previous = self.sample_at
            elapsed_days = (today - self.sample_day).days
            complete = elapsed_days < 7 and all(
                self.sample_day + timedelta(days=i) in days for i in range(elapsed_days + 1)
            )
            increment = 0.0
            interval_start = previous
            for day, amount in sorted(days.items()):
                if day < max(self.first_day, today - timedelta(days=7)):
                    continue
                old = self.watermarks.get(day)
                if old is None:
                    # An unseen date after the migration baseline has never
                    # been counted, even if its record arrives late.
                    if day <= self.sample_day:
                        complete = False
                        interval_start = min(interval_start, datetime.combine(
                            day, datetime.min.time(), local_sample.tzinfo).timestamp())
                    if day == self.first_day:
                        self.watermarks[day] = amount
                        continue
                    old = 0.0
                if amount < old:
                    # Keep the high-water mark to prevent replay. A reset on
                    # an active day invalidates timing until that day closes.
                    if day >= self.sample_day:
                        complete = False
                    continue
                if day < self.sample_day and amount != old:
                    # Retroactive controller correction: count only the new
                    # high-water increment but do not claim precise timing.
                    complete = False
                    interval_start = min(interval_start, datetime.combine(
                        day, datetime.min.time(), local_sample.tzinfo).timestamp())
                increment += amount - old
                self.watermarks[day] = amount
            increment = round(increment, 4)
            if increment > 0:
                self.total = round(self.total + increment, 4)
                self.events.append({"ts": stamp, "start": interval_start, "ml": increment})
            if not complete:
                self.coverage_since = stamp
        self.sample_at, self.sample_day = stamp, today
        cutoff = today - timedelta(days=7)
        self.watermarks = {d: v for d, v in self.watermarks.items() if d >= cutoff}
        self.events = [e for e in self.events if e["ts"] >= stamp - HISTORY_SECONDS]
        return True

    def period(self, start, now):
        # A daily counter tells us how much changed between reads, not when
        # inside that interval. Never assign a boundary-straddling dose to
        # either side of the rolling window by guesswork.
        observed = round(sum(e["ml"] for e in self.events
                             if start <= e.get("start", e["ts"]) and e["ts"] <= now), 4)
        ambiguous = any(e.get("start", e["ts"]) < start < e["ts"] <= now for e in self.events)
        complete = (self.sample_at is not None and self.coverage_since <= start
                    and 0 <= now - self.sample_at <= MAX_INTERVAL and not ambiguous)
        return {"value": observed if complete else None, "observed_ml": observed,
                "complete": complete, "coverage_since": self.coverage_since,
                "source": "dosing_history"}


def daily_period(row, local_now):
    """The device's calendar-day counter requires no local observation window."""
    amount = daily_amount(row)
    return {"value": amount, "observed_ml": amount, "complete": amount is not None,
            "coverage_since": day_start(local_now) if amount is not None else None,
            "source": "dosing_history"}

def day_start(local_now: datetime) -> float:
    return local_now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def safe_text(value):
    return value[:120] if isinstance(value, str) and value else None


def parse_device(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid device response")
    # Explicit allowlist. No credentials, SSID, MAC, license keys or tokens.
    return {
        **{key: safe_text(data.get(key)) for key in ("name", "device_type", "firmware_version", "version", "ip")},
        "connected": optional_bool(data.get("connected")),
        "rssi": number(data.get("rssi")),
        "quality": number(data.get("quality")),
        "license_valid": optional_bool(data.get("license_valid")),
        "license_terms_accepted": optional_bool(data.get("license_terms_accepted")),
    }


def parse_network(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid network response")
    return {
        **{key: safe_text(data.get(key)) for key in ("name", "device_type", "hostname", "ip")},
        "connected": optional_bool(data.get("connected")),
        "rssi": number(data.get("rssi")),
    }


def parse_ui(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid UI response")
    return {key: safe_text(data.get(key)) for key in ("lang", "theme", "bg")}


def parse_history(body, kind, now=None):
    """Confirmed little-endian records: Unix timestamp, pH*100, temperature*100."""
    import struct
    import time
    from statistics import median

    if now is None:
        now = time.time()
    if not isinstance(body, bytes) or len(body) % 8 or len(body) > 262144:
        raise ValueError("Invalid history record length")
    points = {}
    conflicts = set()
    for ts, ph, temp in struct.iter_unpack("<IHH", body):
        raw = ph if kind == "ph" else temp
        if not (946684800 <= ts <= now + 120):
            continue
        if not (0 < raw <= (1400 if kind == "ph" else 6000)):
            continue
        if ts in points and points[ts] != raw:
            conflicts.add(ts)
        points[ts] = raw
    samples = [[ts, points[ts] / 100] for ts in sorted(points) if ts not in conflicts]
    last = samples[-1] if samples else None
    gaps = [b[0]-a[0] for a,b in zip(samples, samples[1:])]
    return {"samples": samples, "count": len(samples), "latest": last,
            "oldest": samples[0][0] if samples else None,
            "median_interval_seconds": median(gaps) if gaps else None}

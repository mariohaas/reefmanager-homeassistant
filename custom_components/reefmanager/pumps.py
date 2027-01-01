# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""ReefManager schedule, pause and seven-day controller history."""
from datetime import datetime, timedelta, timezone

from .controls import Pump
from .model import number, safe_text


def flag(value):
    if type(value) in (int, bool) and value in (0, 1):
        return bool(value)
    return None


def status(data):
    if not isinstance(data, dict) or not isinstance(data.get("pumps"), list):
        raise ValueError("Invalid pump status")
    result = {}
    for row in data["pumps"]:
        port = row.get("port") if isinstance(row, dict) else None
        if type(port) is not int or not 0 <= port <= 255 or port in result:
            raise ValueError("Invalid pump port")
        until = row.get("pauseEndTime")
        if type(until) is not int or not 0 <= until <= 4294967295:
            until = None
        delay = row.get("delayMinutes")
        points = row.get("timePoints")
        slots = []
        if type(delay) is int and delay >= 0 and isinstance(points, list):
            for point in points:
                h = point.get("hour") if isinstance(point, dict) else None
                if type(h) is not int or not 0 <= h < 24 or flag(point.get("active")) is None:
                    slots = None
                    break
                if point["active"]:
                    slots.append((h * 60 + delay) % 1440)
        else:
            slots = None
        result[port] = {
            "name": safe_text(row.get("name")), "until": until, "running": flag(row.get("isDosing")),
            "busy": any(flag(row.get(k)) is True for k in ("isRunning", "isCalibrating")),
            "crash": flag(row.get("crashDetected")), "daily": number(row.get("totalDailyDose")),
            "slots": sorted(set(slots)) if slots is not None else None,
        }
    return result


def pump_state(port, row, vessel, overview, now):
    if not row or not row["name"] or row["until"] is None:
        return None
    vessel = vessel or {}
    overview = overview or {}
    # Reject conflicting identities and require explicit idle and safe indications.
    consistent = vessel.get("name") == row["name"] == overview.get("name")
    running = row["running"] if row["running"] is not None else overview.get("running")
    crash = row["crash"] if row["crash"] is not None else overview.get("crash")
    blocked = (row["busy"] or not consistent or running is not False or crash is not False
               or overview.get("running") is True or overview.get("crash") is True)
    return Pump(port, row["name"], vessel.get("max"), vessel.get("current"),
                row["until"] > now.timestamp(), vessel.get("max"), row["until"], blocked)


def schedule(row, now):
    slots = row["slots"]
    until = row["until"]
    result = {"paused": until > now.timestamp() if until is not None else None,
              "pause_end": None, "next": None, "times": None, "intervals": []}
    if result["paused"]:
        result["pause_end"] = datetime.fromtimestamp(until, timezone.utc)
    if slots is None:
        return result
    result["times"] = [f"{m // 60:02d}:{m % 60:02d}" for m in slots]
    if not slots:
        return result
    result["intervals"] = [b - a for a, b in zip(slots, slots[1:] + [slots[0] + 1440])]
    if until is None or row["crash"] is not False or not row["daily"] or row["daily"] < 0:
        return result
    start = max(until, now.timestamp())
    first = datetime.fromtimestamp(start, now.tzinfo).date()
    for offset in range(3):
        for minute in slots:
            dt = datetime.combine(first + timedelta(days=offset), datetime.min.time(), now.tzinfo)
            dt += timedelta(minutes=minute)
            stamp = dt.timestamp()
            if stamp > now.timestamp() and stamp >= until and datetime.fromtimestamp(stamp, now.tzinfo) == dt:
                result["next"] = dt
                return result
    return result


def history(data):
    if not isinstance(data, dict) or not isinstance(data.get("history"), list):
        raise ValueError("Invalid dosing history")
    days = {}
    for item in data["history"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid day")
        if item.get("date") in (0, "0"):
            continue
        key = str(item.get("date"))
        if len(key) != 8 or not key.isdigit():
            raise ValueError("Invalid date")
        date = datetime.strptime(key, "%Y%m%d").date().isoformat()
        if date in days:
            raise ValueError("Duplicate day")
        day = {"date": date}
        for field in ("scheduled_ml", "manual_ml", "total_ml"):
            val = number(item.get(field))
            day[field] = val if val is not None and val >= 0 else None
        used = item.get("hour_mask")
        paused = item.get("paused_mask")
        for mask, label in ((used, "executed_hours"), (paused, "paused_hours")):
            day[label] = None
            if type(mask) is int and 0 <= mask < 1 << 24 and (label == "executed_hours" or day["executed_hours"] is not None):
                day[label] = [h for h in range(24) if mask & (1 << h)
                              and (label == "executed_hours" or not used & (1 << h))]
        days[date] = day
    return {"latest_date": max(days, default=None), "days": [days[key] for key in sorted(days, reverse=True)[:7]],
            "crash": flag(data.get("crash_detected"))}

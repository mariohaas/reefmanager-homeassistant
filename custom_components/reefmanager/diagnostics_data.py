# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Public fields only. Never copy raw controller log messages to HA."""
from datetime import datetime
import re

from .model import number, optional_bool, safe_text


def health(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid system health")
    return {"reason": safe_text(data.get("reset_reason_text")),
            "code": number(data.get("reset_reason_code")),
            "uptime": number(data.get("uptime_seconds")),
            "firmware": safe_text(data.get("firmware_version"))}


def overview(data):
    if not isinstance(data, dict) or not isinstance(data.get("pumps"), list):
        raise ValueError("Invalid pump overview")
    result = {}
    for item in data["pumps"]:
        port = item.get("port") if isinstance(item, dict) else None
        if type(port) is not int or not 0 <= port <= 255 or port in result:
            raise ValueError("Invalid pump port")
        result[port] = {"name": safe_text(item.get("name")) or f"Port {port}",
                        "running": optional_bool(item.get("isRunning")),
                        "crash": optional_bool(item.get("crashDetected")),
                        "points": number(item.get("activeTimePointsCount"))}
    return result


def logs(body):
    rows = []
    valid = False
    for line in body.decode("utf-8", "replace").splitlines():
        match = re.fullmatch(r"(\d\d\.\d\d\.\d{4} \d\d:\d\d:\d\d) - (.+)", line.strip())
        if not match:
            continue
        try:
            stamp = datetime.strptime(match[1], "%d.%m.%Y %H:%M:%S").isoformat()
        except ValueError:
            continue
        valid = True
        msg = match[2]
        pump = re.fullmatch(r"Pumpe '.*' \(GPIO (\d{1,3})\): (.+)", msg)
        port = int(pump[1]) if pump else None
        if pump and pump[2] == "Scheduled dose skipped (Paused).":
            kind = "pausiert"
        elif msg.startswith("WiFi: Gateway ") and "nicht erreichbar" in msg:
            kind = "Gateway unerreichbar"
        elif msg.startswith("WiFi: Verbindung getrennt"):
            kind = "WLAN getrennt"
        elif re.search(r"\b(error|failed|fehler|fehlgeschlagen|crash|timeout)\b", msg, re.I):
            kind = "Fehlerhinweis"
        elif re.search(r"\b(warnung|warning|alarm)\b", msg, re.I):
            kind = "Warnhinweis"
        else:
            continue
        rows.append({"device_time": stamp, "port": port, "type": kind})
    if body.strip() and not valid:
        raise ValueError("Unknown log format")
    pumps = {}
    for row in rows:
        if row["port"] is not None:
            stats = pumps.setdefault(row["port"], {"paused_count": 0, "entries": []})
            stats["paused_count"] += int(row["type"] == "pausiert")
            stats["entries"].insert(0, row)
            del stats["entries"][25:]
    return {"count": len(rows), "entries": rows[-50:][::-1], "pumps": pumps}


def level_status(item):
    current = item["current"]
    if current is None:
        return None
    if current <= 0.1:
        return "Leer"
    if item["alarm_en"] is None or (item["alarm_en"] and item["alarm_th"] is None):
        return None
    if item["alarm_en"] and current <= (item["alarm_th"] or 100):
        return "Kritisch"
    return "Niedrig" if current <= item["max"] * 0.2 else "Bereit"


def latest_firmware(installed, html):
    if not isinstance(installed, str) or not re.fullmatch(r"\d+\.\d+\.\d+s_BLE", installed):
        return None
    versions = [tuple(map(int, v)) for v in re.findall(
        r"""href=["'](?:\./)?firmware_(\d+)_(\d+)_(\d+)s_BLE\.bin["']""", html, re.I)]
    if not versions:
        return None
    current = tuple(map(int, installed.split("s")[0].split(".")))
    return ".".join(map(str, max(current, max(versions)))) + "s_BLE"

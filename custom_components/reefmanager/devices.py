# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Stable device groups, independent of user labels and transient availability."""


def group_for(key, kh_port):
    if key == "verfuegbar":
        return "root"
    if key == "ph" or key.startswith("ph_"):
        return "ph"
    if key.startswith(("temperatur", "luefter_", "heizer_", "thermometer_")):
        return "temperature"
    if key.startswith("kh_") and kh_port is not None:
        return f"port_{kh_port}"
    if key.startswith(("pump_", "container_")):
        port = key.split("_")[1]
        if port.isdecimal():
            return f"port_{port}"
    return "info"


def descriptor(entry_id, title, group, ports, overview):
    if group == "root":
        return entry_id, title, "ReefManager"
    if group.startswith("port_"):
        port = int(group[5:])
        pump = (overview or {}).get(port)
        label = (pump or {}).get("name") or ports.get(port) or f"Port {port}"
        model = f"{'Dosierpumpe' if pump else 'Kanister'} · Port {port}"
    else:
        label = model = {"info": "Geräteinfos", "ph": "pH", "temperature": "Temperatur"}[group]
    return f"{entry_id}_{group}", f"{title} – {label}", model

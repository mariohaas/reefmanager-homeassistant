# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Read-only measurements, vessel levels, and observed KH consumption."""
from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfVolume
from homeassistant.core import callback

from .entity import ReefEntity
from .extra_entities import container_fields, extra_sensors, FieldSensor

def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts is not None else None


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    added = set()
    pump_ports = set()

    @callback
    def add_new_ports():
        entities = []
        for port, name in coordinator.known_ports.items():
            if port not in added:
                label = name
                entities.append(ContainerSensor(coordinator, port, label))
                entities.append(LevelChangeSensor(coordinator, port, label))
                entities.extend(container_fields(coordinator, port, label))
                added.add(port)
                entities.append(FieldSensor(coordinator, f"container_{port}_status", f"{name} Füllstandsstatus",
                                            ("containers", port, "level_status")))
        for port, row in (coordinator.data.get("overview") or {}).items():
            if port in pump_ports:
                continue
            pump_ports.add(port)
            entities.append(PumpLog(coordinator, port, row["name"]))
            entities.extend(pump_sensors(coordinator, port, row["name"]))
            entities.append(FieldSensor(coordinator, f"pump_{port}_points", f"{row['name']} aktive Zeitpunkte",
                                        ("overview", port, "points"), measurement=True))
        if entities:
            async_add_entities(entities)

    entities = [
        FieldSensor(coordinator, "reset_reason", "Neustartursache", ("health", "reason"),
                    attributes=lambda d: {"code": (d.get("health") or {}).get("code")}),
        FieldSensor(coordinator, "system_uptime", "Gerätelaufzeit", ("health", "uptime"),
                    unit="s", device_class=SensorDeviceClass.DURATION, measurement=True),
        FieldSensor(coordinator, "log_events", "Gefilterte Protokolleinträge", ("logs", "count"),
                    attributes=lambda d: {"entries": (d.get("logs") or {}).get("entries", [])}),
        ValueSensor(coordinator, "ph", "pH"),
        ValueSensor(coordinator, "temperatur", "Temperatur"),
    ]
    if coordinator.kh_port is not None:
        entities += [
            ValueSensor(coordinator, "kh_fuellstand", "KH-Füllstand"),
            ValueSensor(coordinator, "kh_dosierung_gesamt", "KH-Verbrauch gesamt"),
            ValueSensor(coordinator, "kh_dosierung_heute", "KH-Verbrauch heute"),
            ValueSensor(coordinator, "kh_dosierung_24h", "KH-Verbrauch 24h"),
        ]
    async_add_entities(entities)
    async_add_entities(extra_sensors(coordinator))
    add_new_ports()
    entry.async_on_unload(coordinator.async_add_listener(add_new_ports))


class ContainerSensor(ReefEntity, SensorEntity):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:cup-water"

    def __init__(self, coordinator, port, name):
        # Unique ID is tied to port even if the device's label changes later.
        super().__init__(coordinator, f"container_{port}", name)
        self._attr_suggested_object_id = f"kanister_{port}"
        self.port = port

    @property
    def _item(self):
        return (self.coordinator.data.get("containers") or {}).get(self.port)

    @property
    def available(self):
        item = self._item
        return super().available and item is not None and item["current"] is not None

    @property
    def native_value(self):
        item = self._item
        if item is None or item["current"] is None:
            return None
        return round(100 * item["current"] / item["max"], 1)

    @property
    def extra_state_attributes(self):
        item = self._item
        if item is None:
            return {"port": self.port, "container": True}
        return {"port": self.port, "container": True, "name": item["name"],
                "current_ml": item["current"], "max_ml": item["max"],
                "configured_daily_ml": item["daily_dose"], "days_left": item["days_left"],
                "alarm_enabled": item["alarm_en"], "alarm_threshold": item["alarm_th"]}


class ValueSensor(ReefEntity, SensorEntity):
    def __init__(self, coordinator, key, name):
        super().__init__(coordinator, key, name)
        self.key = key
        if key == "temperatur":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_suggested_display_precision = 2
        elif key == "ph":
            self._attr_icon = "mdi:ph"
            self._attr_suggested_display_precision = 3
            if key == "ph":
                self._attr_state_class = SensorStateClass.MEASUREMENT
        else:
            self._attr_native_unit_of_measurement = UnitOfVolume.MILLILITERS
            self._attr_suggested_display_precision = 2
            self._attr_icon = "mdi:water"
            if key == "kh_dosierung_gesamt":
                self._attr_state_class = SensorStateClass.TOTAL_INCREASING
            elif key == "kh_fuellstand":
                self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        data = self.coordinator.data
        if self.key == "ph":
            return data["ph"]["ph"] if data["ph"] else None
        if self.key == "temperatur":
            return data["temperature"]["currentTemp"] if data["temperature"] else None
        if self.key == "kh_fuellstand":
            item = (data["containers"] or {}).get(self.coordinator.kh_port)
            return item["current"] if item else None
        if self.key == "kh_dosierung_gesamt":
            return data["total"]
        return data["today" if self.key == "kh_dosierung_heute" else "rolling"]["value"]

    @property
    def available(self):
        if not super().available:
            return False
        if self.key in ("kh_dosierung_heute", "kh_dosierung_24h", "kh_dosierung_gesamt"):
            return True  # unknown means incomplete period, not 0; total = recorded lower bound
        return self.native_value is not None

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if self.key == "ph":
            ph = data["ph"]
            return {"stable": ph["stable"], "voltage": ph["voltage"],
                    "rawADC": ph["rawADC"], "success": ph["success"]} if ph else {}
        if self.key == "temperatur":
            temp = data["temperature"]
            if temp:
                return {**(temp["control"] or {}), "controls": temp["controls"],
                        "sensors": temp["sensors"], "sensor_count": temp["sensor_count"]}
            return {}
        if self.key in ("kh_dosierung_heute", "kh_dosierung_24h"):
            period = data["today" if self.key == "kh_dosierung_heute" else "rolling"]
            return {"complete": period["complete"], "observed_ml": period["observed_ml"], "coverage_since": iso(period["coverage_since"])}
        if self.key == "kh_dosierung_gesamt":
            event = data["last_dose"]
            return {"description": "Erfasster Verbrauch seit Installation; keine Schätzung bei Datenlücken",
                    "last_dose_ml": event["ml"] if event else None,
                    "last_dose_at": iso(event["ts"]) if event else None}
        if self.key == "kh_fuellstand":
            item = (data["containers"] or {}).get(self.coordinator.kh_port)
            return {"port": self.coordinator.kh_port, "max_ml": item["max"], "configured_daily_ml": item["daily_dose"]} if item else {"port": self.coordinator.kh_port}
        return {}


class LevelChangeSensor(ReefEntity, SensorEntity):
    """Timestamp of the last observed change, never a pump confirmation."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:history"
    _unrecorded_attributes = frozenset({"changes"})

    def __init__(self, coordinator, port, name):
        super().__init__(coordinator, f"container_{port}_level_change", f"{name} letzte Füllstandsänderung")
        self.port = port

    @property
    def available(self):
        item = (self.coordinator.data.get("containers") or {}).get(self.port)
        return super().available and item is not None and item["current"] is not None

    @property
    def native_value(self):
        rows = self.coordinator.levels.history.get(self.port)
        return datetime.fromtimestamp(rows[-1][1], timezone.utc) if rows else None

    @property
    def extra_state_attributes(self):
        rows = self.coordinator.levels.history.get(self.port, [])
        return {
            "port": self.port,
            "delta_ml": rows[-1][2] if rows else None,
            "changes": [
                {"from": iso(start), "observed_at": iso(end), "delta_ml": delta}
                for start, end, delta in reversed(rows)
            ],
        }


class PumpLog(ReefEntity, SensorEntity):
    _attr_icon = "mdi:clipboard-text-clock-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"entries"})

    def __init__(self, coordinator, port, name):
        super().__init__(coordinator, f"pump_{port}_skipped", f"{name} wegen Pause übersprungen (Gerätelog)")
        self.port = port

    @property
    def available(self):
        return super().available and self.coordinator.data.get("logs") is not None

    @property
    def stats(self):
        return (self.coordinator.data.get("logs") or {}).get("pumps", {}).get(self.port, {})

    @property
    def native_value(self):
        return self.stats.get("paused_count", 0) if self.available else None

    @property
    def extra_state_attributes(self):
        return {"port": self.port, "entries": self.stats.get("entries", [])}


def pump_sensors(coordinator, port, name):
    def field(key, label, path, **kwargs):
        return FieldSensor(coordinator, f"pump_{port}_{key}", f"{name} {label}", path, **kwargs)

    def plan_attributes(data):
        plan = data.get("plans", {}).get(port, {})
        end = plan.get("pause_end")
        return {"times": plan.get("times"), "intervals_min": plan.get("intervals"),
                "pause_end": end.isoformat() if end else None}

    yield field("next", "Nächste geplante Dosierung", ("plans", port, "next"),
                device_class=SensorDeviceClass.TIMESTAMP)
    yield field("schedule", "Dosierzeitpunkte", ("plans", port, "times"), attributes=plan_attributes)
    for key, label in (("scheduled_ml", "Zeitplan dosiert heute"), ("manual_ml", "Manuell dosiert heute"),
                       ("total_ml", "Gesamt dosiert heute")):
        yield field(key, label, ("amounts", port, key), unit=UnitOfVolume.MILLILITERS,
                    measurement=True)
    yield field("dose_history", "Dosierhistorie", ("doses", port, "latest_date"),
                attributes=lambda data: {"days": data.get("doses", {}).get(port, {}).get("days", [])})
    yield field("duration", "Letzte manuelle Solllaufzeit", ("manual_commands", port, "duration_s"),
                unit="s", device_class=SensorDeviceClass.DURATION, measurement=True,
                attributes=lambda data: data.get("manual_commands", {}).get(port, {}))

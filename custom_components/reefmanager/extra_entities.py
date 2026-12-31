# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
"""Read-only API fields as independently disableable HA entities."""
from datetime import datetime, timezone

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfVolume
from homeassistant.helpers.entity import EntityCategory

from .entity import ReefEntity

def lookup(data, path):
    for key in path:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


class FieldSensor(ReefEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, key, label, path, *, unit=None, device_class=None,
                 measurement=False, attributes=None, object_id=None):
        super().__init__(coordinator, key, label)
        self.path = path
        self.attributes = attributes
        if object_id:
            self._attr_suggested_object_id = object_id
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        if measurement:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        value = lookup(self.coordinator.data, self.path)
        if isinstance(value, list):
            return ", ".join(str(v) for v in value) if value else "–"
        return value

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        return self.attributes(self.coordinator.data) if self.attributes else {}


class FieldBinary(ReefEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, key, label, path, *, device_class=None, object_id=None):
        super().__init__(coordinator, key, label)
        self.path = path
        self._attr_device_class = device_class
        if object_id:
            self._attr_suggested_object_id = object_id

    @property
    def is_on(self):
        value = lookup(self.coordinator.data, self.path)
        return value if type(value) is bool else None

    @property
    def available(self):
        return super().available and self.is_on is not None


def container_fields(coordinator, port, name):
    key = f"kanister_{port}"
    specs = (
        ("current", "fuellstand", "Restmenge", UnitOfVolume.MILLILITERS, True),
        ("max", "kapazitaet", "Kapazität", UnitOfVolume.MILLILITERS, False),
        ("daily_dose", "solldosierung", "Soll pro Tag", "mL/d", False),
        ("days_left", "restlaufzeit", "Restlaufzeit", "d", False),
        ("alarm_th", "alarmgrenze", "Alarmgrenze (API)", None, False),
    )
    return [
        FieldSensor(coordinator, f"container_{port}_{suffix}", f"{name} {label}",
                    ("containers", port, field), unit=unit, measurement=measurement,
                    object_id=f"{key}_{suffix}",
                    attributes=lambda data, port=port: {"port": port})
        for field, suffix, label, unit, measurement in specs
        if not (port == coordinator.kh_port and field == "current")  # existing KH-Füllstand unique ID retained
    ]


def container_binary(coordinator, port, name):
    key = f"kanister_{port}"
    return FieldBinary(coordinator, f"container_{port}_alarm_enabled", f"{name} Alarm aktiviert",
                       ("containers", port, "alarm_en"), object_id=f"{key}_alarm_aktiviert")


class HistorySensor(ReefEntity, SensorEntity):
    """Last device-logged sample and the full confirmed series, not a live reading."""
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"samples"})
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator, kind, label):
        super().__init__(coordinator, f"{kind}_history", label)
        self.kind = kind
        if kind == "temperature":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_suggested_object_id = "temperatur_verlauf"
        else:
            self._attr_icon = "mdi:ph"
            self._attr_suggested_object_id = "ph_verlauf"

    @property
    def history(self):
        return self.coordinator.data.get(f"{self.kind}_history")

    @property
    def native_value(self):
        h = self.history
        return h["latest"][1] if h and h["latest"] else None

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        h = self.history
        if not h:
            return {}
        return {"samples": h["samples"], "sample_format": "[unix_utc_seconds, value]",
                "count": h["count"], "median_interval_seconds": h["median_interval_seconds"],
                "fresh": self.coordinator.data.get(f"{self.kind}_history_fresh"),
                "latest_sample_at": datetime.fromtimestamp(h["latest"][0], timezone.utc).isoformat() if h["latest"] else None,
                "oldest_sample_at": datetime.fromtimestamp(h["oldest"], timezone.utc).isoformat() if h["oldest"] else None}


class HistoryTimestamp(ReefEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, kind, label):
        key = "ph" if kind == "ph" else "temperatur"
        super().__init__(coordinator, f"{key}_letzte_protokollierte_messung", label)
        self.kind = kind

    @property
    def native_value(self):
        h = self.coordinator.data.get(f"{self.kind}_history")
        return datetime.fromtimestamp(h["latest"][0], timezone.utc) if h and h["latest"] else None

    @property
    def available(self):
        return super().available and self.native_value is not None


def extra_sensors(c):
    temp = ("temperature", "control")
    specs = [
        ("ph_spannung", "pH Sondenspannung", ("ph", "voltage"), "V", None, True),
        ("ph_adc", "pH ADC-Rohwert", ("ph", "rawADC"), None, None, True),
        ("temperatur_soll", "Temperatur Soll", temp+("targetTemp",), "°C", SensorDeviceClass.TEMPERATURE, False),
        ("temperatur_offset", "Temperatur Offset (API)", temp+("offset",), None, None, False),
        ("temperatur_regelabweichung", "Temperatur Regelabweichung (API)", temp+("deviation",), None, None, False),
        ("temperatur_alarm_oben", "Temperatur Alarmgrenze oben", temp+("alarmHighThreshold",), "°C", SensorDeviceClass.TEMPERATURE, False),
        ("temperatur_alarm_unten", "Temperatur Alarmgrenze unten", temp+("alarmLowThreshold",), "°C", SensorDeviceClass.TEMPERATURE, False),
        ("temperatur_alarmstatus", "Temperatur Alarmstatus (API-Code)", temp+("alarmState",), None, None, False),
        ("luefter_stufe", "Lüfter aktuelle Stufe (API)", temp+("currentActualFanSpeed",), None, None, True),
        ("luefter_min", "Lüfter minimale Stufe (API)", temp+("minFanSpeed",), None, None, False),
        ("luefter_max", "Lüfter maximale Stufe (API)", temp+("maxFanSpeed",), None, None, False),
        ("luefter_max_abweichung", "Lüfter maximale Abweichung (API)", temp+("fanMaxDeviation",), None, None, False),
        ("thermometer_port", "Thermometer Port", temp+("thermometerPort",), None, None, False),
        ("luefter_ports", "Lüfter Ports", temp+("fanPorts",), None, None, False),
        ("heizer_ports", "Heizer Ports", temp+("heaterPorts",), None, None, False),
        ("temperatursensoren_anzahl", "Weitere Temperatursensoren Anzahl", ("temperature","sensor_count"), None, None, False),
        ("firmware", "Firmware", ("device","firmware_version"), None, None, False),
        ("geraetename", "Gerätename", ("device","name"), None, None, False),
        ("geraetetyp", "Gerätetyp", ("device","device_type"), None, None, False),
        ("hostname", "Hostname", ("network","hostname"), None, None, False),
        ("ip_adresse", "IP-Adresse", ("network","ip"), None, None, False),
        ("wlan_rssi", "WLAN Signalstärke", ("network","rssi"), "dBm", SensorDeviceClass.SIGNAL_STRENGTH, True),
        ("wlan_rssi_name", "WLAN Signalstärke (Geräte-API)", ("device","rssi"), "dBm", SensorDeviceClass.SIGNAL_STRENGTH, True),
        ("wlan_qualitaet", "WLAN Qualität (API)", ("device","quality"), None, None, True),
        ("ui_sprache", "Weboberfläche Sprache", ("ui","lang"), None, None, False),
        ("ui_design", "Weboberfläche Design", ("ui","theme"), None, None, False),
        ("ui_hintergrund", "Weboberfläche Hintergrund", ("ui","bg"), None, None, False),
    ]
    entities = [FieldSensor(c,key,label,path,unit=unit,device_class=cls,measurement=measurement)
                for key,label,path,unit,cls,measurement in specs]
    entities += [
        HistorySensor(c, "ph", "pH letzter protokollierter Wert"),
        HistorySensor(c, "temperature", "Temperatur letzter protokollierter Wert"),
        HistoryTimestamp(c, "ph", "pH letzter Protokollzeitpunkt"),
        HistoryTimestamp(c, "temperature", "Temperatur letzter Protokollzeitpunkt"),
    ]
    return entities


def extra_binaries(c):
    return [
        FieldBinary(c, "ph_stabil", "pH stabil", ("ph","stable")),
        FieldBinary(c, "ph_api_erfolg", "pH API Erfolg", ("ph","success")),
        FieldBinary(c, "ph_verlauf_aktuell", "pH Protokoll aktuell", ("ph_history_fresh",)),
        FieldBinary(c, "temperatur_verlauf_aktuell", "Temperatur Protokoll aktuell", ("temperature_history_fresh",)),
        FieldBinary(c, "luefter_laeuft", "Lüfter läuft", ("temperature","control","fanRunning"), device_class=BinarySensorDeviceClass.RUNNING),
        FieldBinary(c, "heizer_laeuft", "Heizer läuft", ("temperature","control","heaterRunning"), device_class=BinarySensorDeviceClass.RUNNING),
        FieldBinary(c, "wlan_verbunden", "WLAN verbunden", ("network","connected"), device_class=BinarySensorDeviceClass.CONNECTIVITY),
        FieldBinary(c, "geraete_api_verbunden", "Geräte-API meldet verbunden", ("device","connected"), device_class=BinarySensorDeviceClass.CONNECTIVITY),
        FieldBinary(c, "lizenz_gueltig", "Lizenz gültig", ("device","license_valid")),
        FieldBinary(c, "lizenz_bedingungen", "Lizenzbedingungen akzeptiert", ("device","license_terms_accepted")),
    ]

# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Required Notice: Copyright 2026 mariohaas (https://github.com/mariohaas/reefmanager-homeassistant)
# https://polyformproject.org/licenses/noncommercial/1.0.0
import asyncio
import importlib
import json
import struct
from datetime import datetime
from pathlib import Path
import sys
import types
import unittest
from zoneinfo import ZoneInfo

# Import pure modules without loading the Home Assistant package entry point.
package = types.ModuleType("reefmanager")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "reefmanager")]
sys.modules["reefmanager"] = package
model = importlib.import_module("reefmanager.model")
api = importlib.import_module("reefmanager.api")


def vessel(ml, capacity=500):
    return {"current": ml, "max": capacity}


class LedgerTests(unittest.TestCase):
    def test_refill_pause_manual_dose_and_duplicates(self):
        ledger = model.Ledger()
        for ts, val in [(1000, 350), (1060, 350), (1120, 340), (1180, 500), (1240, 490), (1240, 490)]:
            ledger.observe(ts, vessel(val))
        self.assertEqual(ledger.total, 20)
        self.assertEqual(len(ledger.events), 2)
        self.assertEqual(ledger.period(1000, 1240)["value"], 20)

    def test_invalid_is_not_zero_and_recovery(self):
        ledger = model.Ledger()
        ledger.observe(1000, vessel(350))
        ledger.observe(1060, vessel(340))
        ledger.observe(1120, None)
        self.assertIsNone(ledger.period(1000, 1120)["value"])
        ledger.observe(1180, vessel(300))
        ledger.observe(1240, vessel(295))
        self.assertEqual(ledger.total, 15)
        self.assertIsNone(ledger.period(1000, 1240)["value"])
        self.assertEqual(ledger.period(1000, 1240)["observed_ml"], 15)
        self.assertEqual(ledger.period(1180, 1240)["value"], 5)

    def test_restart_no_guess_no_double(self):
        ledger = model.Ledger()
        ledger.observe(1000, vessel(350))
        ledger.observe(1060, vessel(340))
        recovered = model.Ledger(json.loads(json.dumps(ledger.dump())))
        recovered.observe(1120, vessel(330))
        self.assertEqual(recovered.total, 10)
        self.assertIsNone(recovered.period(1000, 1120)["value"])
        recovered.observe(1180, vessel(327))
        self.assertEqual(recovered.total, 13)

    def test_missed_poll_and_capacity_change(self):
        ledger = model.Ledger()
        ledger.observe(1000, vessel(350))
        ledger.observe(1300, vessel(300))
        ledger.observe(1360, vessel(200, 300))
        self.assertEqual(ledger.total, 0)
        self.assertIsNone(ledger.period(1000, 1360)["value"])

    def test_rolling_window(self):
        ledger = model.Ledger()
        for i in range(1442):
            ledger.observe(1000+i*60, vessel(490 if i == 0 else 480 if i < 1441 else 475))
        now = 1000+1441*60
        self.assertEqual(ledger.period(now-86400, now)["value"], 15)
        self.assertEqual(ledger.period(now-86399, now)["value"], 5)
        self.assertEqual(ledger.total, 15)

    def test_dst_midnight(self):
        tz = ZoneInfo("Europe/Berlin")
        for date, hours in [((2026, 3, 29), 23), ((2026, 10, 25), 25)]:
            day = datetime(*date, 12, tzinfo=tz)
            next_mid = datetime(*date, 23, 59, 59, tzinfo=tz).timestamp()+1
            self.assertEqual(next_mid - model.day_start(day), hours*3600)


class DoseLedgerTests(unittest.TestCase):
    tz = ZoneInfo("Europe/Berlin")

    def snapshot(self, ledger, when, **days):
        local = datetime.fromisoformat(when).replace(tzinfo=self.tz)
        rows = [{"date": date, "total_ml": amount} for date, amount in days.items()]
        return ledger.observe_history(local.timestamp(), local, {"days": rows})

    def test_manual_today_without_observation(self):
        local = datetime(2027, 1, 1, 12, tzinfo=self.tz)
        period = model.daily_period({"manual_ml": 5, "scheduled_ml": 0, "total_ml": 5}, local)
        self.assertEqual(period["value"], 5)
        self.assertTrue(period["complete"])
        self.assertEqual(period["coverage_since"], model.day_start(local))
        self.assertEqual(model.daily_period({"manual_ml": 5, "scheduled_ml": 0}, local)["value"], 5)
        self.assertEqual(model.daily_period({"total_ml": 0}, local)["value"], 0)
        self.assertIsNone(model.daily_period({"manual_ml": 5}, local)["value"])
        self.assertIsNone(model.daily_period({}, local)["value"])

    def test_migration_retains_legacy_total_no_double_count(self):
        old = model.Ledger()
        old.observe(1000, vessel(350))
        old.observe(1060, vessel(345))
        ledger = model.DoseLedger(old.dump())
        self.snapshot(ledger, "2027-01-01T10:00", **{"2027-01-01": 5})
        self.assertEqual(ledger.total, 5)
        self.snapshot(ledger, "2027-01-01T10:01", **{"2027-01-01": 10})
        self.assertEqual(ledger.total, 10)
        restored = model.DoseLedger(json.loads(json.dumps(ledger.dump())))
        self.assertEqual(restored.dump(), ledger.dump())
        self.assertFalse(self.snapshot(restored, "2027-01-01T10:01", **{"2027-01-01": 10}))
        self.snapshot(restored, "2027-01-01T10:02", **{"2027-01-01": 10})
        self.assertEqual(restored.total, 10)
        self.snapshot(restored, "2027-01-01T13:00", **{"2027-01-01": 15})
        self.assertEqual(restored.total, 15)

    def test_midnight_and_restart_recover_both_days(self):
        ledger = model.DoseLedger()
        self.snapshot(ledger, "2027-01-01T23:55", **{"2027-01-01": 5})
        restored = model.DoseLedger(ledger.dump())
        self.snapshot(restored, "2027-01-02T00:05", **{"2027-01-01": 8, "2027-01-02": 2})
        self.assertEqual(restored.total, 5)
        self.snapshot(restored, "2027-01-02T00:06", **{"2027-01-01": 8, "2027-01-02": 2})
        self.assertEqual(restored.total, 5)
        self.snapshot(restored, "2027-01-02T00:07", **{"2027-01-01": 8, "2027-01-02": 7})
        self.assertEqual(restored.total, 10)

    def test_rolling_boundary_no_guess_and_stale(self):
        ledger = model.DoseLedger()
        self.snapshot(ledger, "2027-01-01T09:00", **{"2027-01-01": 0})
        self.snapshot(ledger, "2027-01-01T09:01", **{"2027-01-01": 5})
        self.snapshot(ledger, "2027-01-02T09:00", **{"2027-01-01": 5, "2027-01-02": 0})
        now = ledger.sample_at
        self.assertEqual(ledger.period(now-86400, now)["value"], 5)
        self.assertIsNone(ledger.period(now-86400+30, now)["value"])
        self.assertEqual(ledger.period(now-86400+30, now)["observed_ml"], 0)
        self.snapshot(ledger, "2027-01-02T09:01", **{"2027-01-01": 5, "2027-01-02": 0})
        now = ledger.sample_at
        self.assertEqual(ledger.period(now-86400, now)["value"], 0)
        self.assertIsNone(ledger.period(now-86400, now+151)["value"])

    def test_counter_reset_never_replays_previous_doses(self):
        ledger = model.DoseLedger()
        self.snapshot(ledger, "2027-01-01T10:00", **{"2027-01-01": 0})
        self.snapshot(ledger, "2027-01-01T10:01", **{"2027-01-01": 5})
        self.snapshot(ledger, "2027-01-01T10:02", **{"2027-01-01": 0})
        restored = model.DoseLedger(ledger.dump())
        self.snapshot(restored, "2027-01-01T10:03", **{"2027-01-01": 5})
        self.assertEqual(restored.total, 5)
        self.snapshot(restored, "2027-01-01T10:04", **{"2027-01-01": 7})
        self.assertEqual(restored.total, 7)

    def test_missing_day_and_out_of_order(self):
        ledger = model.DoseLedger()
        self.snapshot(ledger, "2027-01-01T10:00", **{"2027-01-01": 0})
        self.assertFalse(self.snapshot(ledger, "2027-01-01T10:01", **{}))
        self.snapshot(ledger, "2027-01-03T10:00", **{"2027-01-01": 5, "2027-01-03": 2})
        self.assertEqual(ledger.total, 7)
        self.assertIsNone(ledger.period(ledger.sample_at-86400, ledger.sample_at)["value"])
        self.assertFalse(self.snapshot(ledger, "2027-01-02T10:00", **{"2027-01-02": 20}))
        self.assertEqual(ledger.total, 7)
        self.snapshot(ledger, "2027-01-03T10:01", **{"2027-01-01": 5, "2027-01-02": 20, "2027-01-03": 2})
        self.assertEqual(ledger.total, 27)
        self.snapshot(ledger, "2027-01-03T10:02", **{"2027-01-01": 5, "2027-01-02": 20, "2027-01-03": 2})
        self.assertEqual(ledger.total, 27)

    def test_rolling_is_86400_seconds_across_dst(self):
        ledger = model.DoseLedger()
        self.snapshot(ledger, "2026-03-28T12:00", **{"2026-03-28": 0})
        self.snapshot(ledger, "2026-03-28T12:01", **{"2026-03-28": 5})
        self.snapshot(ledger, "2026-03-29T13:00", **{"2026-03-28": 5, "2026-03-29": 0})
        now = ledger.sample_at
        self.assertEqual(ledger.period(now-86400, now)["value"], 5)


class KHCoordinatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_drives_today_and_total_without_container(self):
        from unittest.mock import AsyncMock, MagicMock, patch
        from types import SimpleNamespace
        tz = ZoneInfo("Europe/Berlin")
        stamp = datetime(2027, 1, 1, 12, tzinfo=tz).timestamp()
        dt = SimpleNamespace(as_local=lambda value: value.astimezone(tz))
        with patch.dict(sys.modules, {
            "homeassistant": MagicMock(),
            "homeassistant.const": SimpleNamespace(CONF_HOST="host"),
            "homeassistant.helpers": MagicMock(),
            "homeassistant.helpers.aiohttp_client": SimpleNamespace(async_get_clientsession=MagicMock()),
            "homeassistant.helpers.event": MagicMock(),
            "homeassistant.helpers.storage": MagicMock(),
            "homeassistant.helpers.update_coordinator": SimpleNamespace(DataUpdateCoordinator=object),
            "homeassistant.util": SimpleNamespace(dt=dt),
        }):
            module = importlib.import_module("reefmanager.coordinator")
        coordinator = object.__new__(module.ReefCoordinator)
        coordinator._lock = asyncio.Lock()
        coordinator._stopping = False
        coordinator._last_minute = None
        coordinator.data = None
        coordinator.kh_port = 7
        coordinator.temperature_port = None
        coordinator.known_ports = {}
        coordinator._dirty = False
        coordinator._doses = {}
        coordinator._dose_errors = {}
        coordinator.ledger = model.DoseLedger()
        coordinator._save = AsyncMock()
        coordinator._slow_data = AsyncMock()
        coordinator.client = SimpleNamespace(complete_status=AsyncMock())
        amount = 5

        async def read(group):
            if group == (api.PUMP_HISTORY[7],):
                return {"doses_7": {"days": [{"date": "2027-01-01",
                    "total_ml": amount, "scheduled_ml": 0, "manual_ml": amount}]}, "errors": {}}
            return {"overview": {}, "pump_status": {}, "errors": {}, "http_ok": ["overview"],
                    "temperature": None, "containers": None, "times": {}}
        coordinator.client.read_all = AsyncMock(side_effect=read)
        with patch.object(module.time, "time", return_value=stamp):
            result = await coordinator._async_update_data()
        self.assertEqual(result["today"]["value"], 5)
        self.assertEqual(result["amounts"][7]["manual_ml"], 5)
        self.assertEqual(result["total"], 0)  # initial baseline
        self.assertIsNone(result["rolling"]["value"])
        amount = 10
        with patch.object(module.time, "time", return_value=stamp+60):
            result = await coordinator._async_update_data()
        self.assertEqual(result["today"]["value"], 10)
        self.assertEqual(result["total"], 5)
        self.assertEqual(coordinator.client.read_all.await_args_list[1].args[0], (api.PUMP_HISTORY[7],))


class ParserTests(unittest.TestCase):
    def test_synthetic_history(self):
        rows = [(1700000000,805,2500),(1700000600,806,2510),(1700001200,807,2520)]
        binary = b"".join(struct.pack("<IHH", *r) for r in rows + [rows[-1], (0,0,0)])
        ph = model.parse_history(binary, "ph", now=1700001300)
        temp = model.parse_history(binary, "temperature", now=1700001300)
        self.assertEqual(ph["latest"], [1700001200,8.07])
        self.assertEqual(temp["latest"], [1700001200,25.2])
        self.assertEqual(ph["count"], 3)
        self.assertEqual(ph["median_interval_seconds"], 600)
        with self.assertRaises(ValueError):
            model.parse_history(binary+b"x","ph",now=1700001300)
        conflict = model.parse_history(binary+struct.pack("<IHH",1700001200,808,2520),"ph",now=1700001300)
        self.assertEqual(conflict["latest"],[1700000600,8.06])

    def test_device_whitelist(self):
        data={"name":"Test ReefManager","device_type":"ReefManager","firmware_version":"test","connected":True,"ip":"192.168.123.45","rssi":-50,"quality":90,"ssid":"example","mac_address":"example","password":"example"}
        p=model.parse_device(data)
        self.assertEqual(p["firmware_version"],"test")
        self.assertEqual(p["quality"],90)
        self.assertFalse(any(key in p for key in ("ssid","mac_address","password")))
        n=model.parse_network({"hostname":"example","rssi":-50,"connected":True,"mac":"example","license_status":"example"})
        self.assertEqual(n["hostname"],"example")
        self.assertNotIn("license_status",n)
        self.assertEqual(model.parse_ui({"lang":"de","theme":"dark","bg":"example.png"})["theme"],"dark")

    def test_container_fields(self):
        row={"port":5,"name":"Example","max":1000,"current":800,"alarm_en":False,"alarm_th":100,"daily_dose":25,"days_left":32}
        parsed=model.parse_containers({"containers":[row]})
        self.assertEqual(parsed[5], {k:v for k,v in row.items() if k != "port"})
        self.assertEqual(model.parse_ph({"success":True,"ph":8.05,"voltage":1.5,"rawADC":1000,"isStable":True})["ph"],8.05)

    def test_explicit_temperature_selection(self):
        data=model.parse_temperature({"controls":[{"port":5,"currentTemp":25,"targetTemp":26},{"port":8,"currentTemp":23.5,"password":"example"}],"sensors":[]})
        self.assertEqual(model.select_temperature(data,5)["currentTemp"],25)
        self.assertEqual(model.select_temperature(data,8)["currentTemp"],23.5)
        self.assertIsNone(model.select_temperature(data,99)["currentTemp"])
        self.assertIsNone(model.select_temperature(data,None)["currentTemp"])
        self.assertNotIn("password",data["controls"][1])
        self.assertIsNone(model.select_temperature(model.parse_temperature({"controls":[]}),5)["currentTemp"])
        with self.assertRaises(ValueError):
            model.parse_temperature({"controls":[{"port":5},{"port":5}]})

    def test_missing_values(self):
        self.assertIsNone(model.parse_containers({"containers":[{"port":5,"name":"KH","max":500} ]})[5]["current"])
        self.assertIsNone(model.parse_containers({"containers":[{"port":5,"name":"KH","max":500,"current":None} ]})[5]["current"])
        self.assertEqual(model.parse_containers({"containers":[{"port":5,"name":"KH","max":500,"current":0} ]})[5]["current"], 0)
        with self.assertRaises(ValueError):
            model.parse_ph({"success":False,"ph":8})

    def test_duplicate_ports(self):
        with self.assertRaises(ValueError):
            model.parse_containers({"containers":[{"port":5},{"port":5}]})

    def test_host_validation(self):
        self.assertEqual(api.validate_host(" 192.168.123.45 "), "192.168.123.45")
        for candidate in ["https://evil.example", "192.168.123.45/api", "127.0.0.1", "8.8.8.8"]:
            with self.assertRaises(ValueError):
                api.validate_host(candidate)


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self.payload = payload
    async def __aenter__(self):
        return self
    async def __aexit__(self, *_):
        return None
    async def read(self):
        return json.dumps(self.payload).encode()


class FakeSession:
    def __init__(self):
        self.calls = []
    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if url.endswith("/api/ph/live"):
            return FakeResponse(200, {"success":True,"ph":7.8,"isStable":True})
        if url.endswith("/api/containers"):
            return FakeResponse(503, {})
        return FakeResponse(200, {"controls":[{"port":5,"currentTemp":25.2}]})


class ApiTests(unittest.TestCase):
    def test_no_retry_after_auth_denial_and_allowlist(self):
        class Denied(FakeSession):
            def get(self,url,**kwargs):
                self.calls.append((url,kwargs))
                return FakeResponse(403,{})
        session=Denied()
        client=api.ReefClient(session,'192.168.123.45')
        asyncio.run(client.read_all())
        result=asyncio.run(client.read_all())
        self.assertEqual(len(session.calls),3)
        self.assertEqual(result['errors']['ph'],'HTTP 403')
        with self.assertRaises(ValueError):
            asyncio.run(client.read_all((('bad','/api/ble/stop',lambda x:x),)))

    def test_only_three_gets_failure_is_independent(self):
        session = FakeSession()
        result = asyncio.run(api.ReefClient(session, "192.168.123.45").read_all())
        self.assertEqual(len(session.calls), 3)
        self.assertEqual([x[0] for x in session.calls], ["http://192.168.123.45"+path for _,path,_ in api.ENDPOINTS])
        self.assertTrue(all(not x[1]["allow_redirects"] for x in session.calls))
        self.assertIsNone(result["containers"])
        self.assertEqual(model.select_temperature(result["temperature"],5)["currentTemp"], 25.2)
        self.assertEqual(result["ph"]["ph"], 7.8)


diag = importlib.import_module("reefmanager.diagnostics_data")


class DiagnosticTests(unittest.TestCase):
    def test_log_minimization(self):
        data = diag.logs(b"01.01.2027 09:29:59 - Pumpe 'X' (GPIO 7): Scheduled dose skipped (Paused).\n"
                         b"01.01.2027 09:30:00 - WiFi: Verbindung getrennt, secret\n"
                         b"01.01.2027 09:30:01 - System: error secret")
        self.assertEqual(data["count"], 3)
        self.assertNotIn("secret", str(data))
        self.assertEqual(data["entries"][-1], {"port": 7, "device_time": "2027-01-01T09:29:59", "type": "pausiert"})
        with self.assertRaises(ValueError):
            diag.logs(b"<html>not a log</html>")

    def test_health(self):
        row = diag.health({"reset_reason_text": "Power on", "reset_reason_code": 1,
                           "uptime_seconds": 200, "mac_address": "secret"})
        self.assertEqual(row["uptime"], 200)
        self.assertNotIn("secret", str(row))

    def test_running_is_not_schedule(self):
        rows = diag.overview({"pumps": [{"port": 5, "activeTimePointsCount": 2, "isRunning": False}]})
        self.assertFalse(rows[5]["running"])
        self.assertIsNone(rows[5]["crash"])
        self.assertEqual(rows[5]["points"], 2)
        with self.assertRaises(ValueError):
            diag.overview({"pumps": [{"port": 0}, {"port": 0}]})

    def test_level_warning(self):
        item = dict(vessel(100), alarm_en=True, alarm_th=100)
        self.assertEqual(diag.level_status(item), "Kritisch")
        item["alarm_en"] = False
        self.assertEqual(diag.level_status(item), "Niedrig")
        item["current"] = 0
        self.assertEqual(diag.level_status(item), "Leer")
        item["current"] = None
        self.assertIsNone(diag.level_status(item))

    def test_stable_channel_only(self):
        listing = ' '.join(f'<a href="firmware_{v}.bin">' for v in (
            "4_3_9s_BLE", "4_3_10s_BLE", "4_4_0DEV_BLE", "4_5_0s_BLE_LOG"))
        self.assertEqual(diag.latest_firmware("4.3.8s_BLE", listing), "4.3.10s_BLE")
        self.assertIsNone(diag.latest_firmware("4.3.8DEV_BLE", listing))
        self.assertIsNone(diag.latest_firmware("4.3.8s_BLE", ""))


pumps = importlib.import_module("reefmanager.pumps")


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.zone = ZoneInfo("Europe/Berlin")
        self.now = datetime(2027, 1, 1, 10, 48, tzinfo=self.zone)
        self.row = {"port": 7, "name": "Example", "pauseEndTime": 0, "totalDailyDose": 10,
                    "isDosing": False, "crashDetected": False, "delayMinutes": 30,
                    "timePoints": [{"hour": 9, "active": True}, {"hour": 11, "active": False}]}

    def parse(self):
        return pumps.status({"pumps": [self.row]})[7]

    def test_timed_pause_skips_next_morning(self):
        self.row["pauseEndTime"] = int(datetime(2027, 1, 2, 10, 53, tzinfo=self.zone).timestamp())
        result = pumps.schedule(self.parse(), self.now)
        self.assertTrue(result["paused"])
        self.assertEqual(result["next"], datetime(2027, 1, 3, 9, 30, tzinfo=self.zone))
        self.assertEqual(result["intervals"], [1440])

    def test_hourly(self):
        self.row.update(delayMinutes=0, timePoints=[dict(hour=i, active=1) for i in range(24)])
        result = pumps.schedule(self.parse(), self.now)
        self.assertEqual(result["intervals"], [60] * 24)
        self.assertEqual(result["next"].hour, 11)
        self.assertEqual(result["next"].minute, 0)

    def test_midnight_and_dst(self):
        self.row.update(delayMinutes=90, timePoints=[dict(hour=23, active=True)])
        self.assertEqual(pumps.schedule(self.parse(), self.now)["times"], ["00:30"])
        self.row.update(delayMinutes=30, timePoints=[dict(hour=2, active=True)])
        now = datetime(2027, 3, 28, 1, tzinfo=self.zone)
        self.assertEqual(pumps.schedule(self.parse(), now)["next"].day, 29)

    def test_missing_pause_or_crash(self):
        self.row["crashDetected"] = True
        self.assertIsNone(pumps.schedule(self.parse(), self.now)["next"])
        del self.row["pauseEndTime"]
        self.assertIsNone(pumps.schedule(self.parse(), self.now)["paused"])
    def test_history(self):
        record = {"date": 20270101, "scheduled_ml": 2.4, "manual_ml": 3, "total_ml": 5.4,
                  "hour_mask": 1 + (1 << 23), "paused_mask": 3}
        day = pumps.history({"history": [record]})["days"][0]
        self.assertEqual(day["date"], "2027-01-01")
        self.assertEqual(day["executed_hours"], [0, 23])
        self.assertEqual(day["paused_hours"], [1])
        self.assertEqual(day["total_ml"], 5.4)

    def test_missing_fields_never_zero(self):
        day = pumps.history({"history": [{"date": "20270101"}]})["days"][0]
        self.assertIsNone(day["total_ml"])
        self.assertIsNone(day["executed_hours"])
        with self.assertRaises(ValueError):
            pumps.history({"history": [{"date": "20270230"}]})


class PumpHTTPTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_url(self):
        class Session:
            def get(self, url, **kwargs):
                self.url = url
                return FakeResponse(200, {"history": []})
        s = Session()
        c = api.ReefClient(s, "192.168.1.1")
        result = await c.read_all((api.PUMP_HISTORY[7],))
        self.assertEqual(s.url, "http://192.168.1.1/api/pump/getHistory?port=7")
        self.assertEqual(result["doses_7"]["days"], [])


devices = importlib.import_module("reefmanager.devices")


class DeviceTests(unittest.TestCase):
    def test_controller_and_diagnostics(self):
        self.assertEqual(devices.group_for("verfuegbar", 27), "root")
        for key in ("firmware", "hostname", "wlan_rssi", "reset_reason", "log_events"):
            self.assertEqual(devices.group_for(key, 27), "info")

    def test_water_measurements(self):
        for key in ("ph", "ph_history", "ph_stabil", "ph_letzte_protokollierte_messung"):
            self.assertEqual(devices.group_for(key, None), "ph")
        for key in ("temperatur", "temperature_history", "luefter_min", "heizer_laeuft",
                    "thermometer_port", "temperatursensoren_anzahl"):
            self.assertEqual(devices.group_for(key, None), "temperature")

    def test_pump_and_container_share_port(self):
        for key in ("pump_0_paused", "container_0", "container_0_warning", "kh_dosierung_heute"):
            self.assertEqual(devices.group_for(key, 0), "port_0")
        self.assertEqual(devices.group_for("container_22", 0), "port_22")

    def test_identity_survives_rename_and_offline(self):
        a = devices.descriptor("A", "Reef", "port_7", {7: "KH"}, None)
        b = devices.descriptor("A", "Reef", "port_7", {7: "Ca"}, {7: {"name": "Ca"}})
        c = devices.descriptor("B", "Reef", "port_7", {7: "Ca"}, None)
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(a[0], c[0])
        self.assertNotEqual(a[1], b[1])
        self.assertEqual(devices.descriptor("A", "Reef", "root", {}, None)[0], "A")


class PumpDetailTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_and_schedule_without_log_access(self):
        class Session:
            def get(self, url, **kwargs):
                if url.endswith("/api/logs"):
                    return FakeResponse(401, {})
                if url.endswith("/api/pump/status?port=7"):
                    return FakeResponse(200, {"pumps": [dict(
                        port=7, name="Test", isRunning=False, isCalibrating=False,
                        isDosing=False, totalDailyDose=10, delayMinutes=30,
                        pauseEndTime=1798883580, crashDetected=False,
                        timePoints=[dict(hour=h, active=h == 9, factor=1.0) for h in range(24)])]})
                if url.endswith("/api/pump/getHistory?port=7"):
                    return FakeResponse(200, {"status": "success", "port": 7,
                        "crash_detected": False, "history": [
                            dict(date=d, scheduled_ml=0, manual_ml=0, total_ml=0,
                                 hour_mask=0, paused_mask=512, flags=0)
                            for d in (20261225, 20261226, 20261227, 20261228,
                                      20261230, 20261231, 20270101)]})
                raise AssertionError(url)
        client = api.ReefClient(Session(), "192.168.1.1")
        data = await client.read_all((api.SYSTEM[1], api.PUMP_HISTORY[7]))
        await client.complete_status(data, [7], float("inf"))
        self.assertEqual(data["errors"], {"logs": "HTTP 401"})
        zone = ZoneInfo("Europe/Berlin")
        plan = pumps.schedule(data["pump_status"][7], datetime(2027, 1, 1, 12, tzinfo=zone))
        self.assertTrue(plan["paused"])
        self.assertEqual(plan["times"], ["09:30"])
        self.assertEqual(plan["next"], datetime(2027, 1, 3, 9, 30, tzinfo=zone))
        days = data["doses_7"]["days"]
        self.assertEqual(len(days), 7)
        self.assertEqual([d["paused_hours"] for d in days], [[9]] * 7)
        self.assertEqual(days[0]["total_ml"], 0)

    async def test_isolated_port_error(self):
        class Session:
            def get(self, url, **kwargs):
                if url.endswith("port=7"):
                    return FakeResponse(500, {})
                return FakeResponse(200, {"pumps": [dict(port=8, name="A", pauseEndTime=0)]})
        client = api.ReefClient(Session(), "192.168.1.1")
        data = {"errors": {}}
        await client.complete_status(data, [7, 8], float("inf"))
        self.assertEqual(set(data["pump_status"]), {8})
        self.assertEqual(data["errors"], {"status_7": "HTTP 500"})

class ReadOnlyTests(unittest.TestCase):
    def test_only_read_endpoints(self):
        import ast
        root = Path(package.__path__[0])
        for path in root.glob("*.py"):
            tree = ast.parse(path.read_text())
            for call in ast.walk(tree):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    self.assertNotIn(call.func.attr, {"post", "put", "patch", "delete", "request"}, path)
        for _, path, _ in api.ALL_ENDPOINTS:
            self.assertNotIn("/auth/", path)
            self.assertNotIn(path, {"/api/pump/setPause", "/api/pump/startDoseAmount", "/api/containers/action"})
        for name in ("number", "button", "datetime", "switch", "controls", "pump_entity"):
            self.assertFalse((root / (name + ".py")).exists())

    def test_migration_preserves_sensors_and_config(self):
        from unittest.mock import MagicMock, patch
        from types import SimpleNamespace
        hass = MagicMock()
        entry = SimpleNamespace(entry_id="abc", data={"host": "192.168.1.1", "password": "test", "kh_port": 0})
        er = MagicMock()
        obsolete = ["number.pump_0_manual_ml", "number.container_0_correct", "button.pump_0_dose_now",
                    "button.pump_0_start_pause", "button.pump_0_resume", "datetime.pump_0_pause_until"]
        keep = ["sensor.pump_0_manual_ml", "sensor.pump_0_total_ml", "binary_sensor.pump_0_paused",
                "sensor.kh_dosierung_heute", "sensor.ph"]
        er.async_entries_for_config_entry.return_value = [
            SimpleNamespace(platform="reefmanager", entity_id=x, unique_id="abc_" + x.split(".")[1])
            for x in obsolete + keep]
        with patch.dict(sys.modules, {"homeassistant": MagicMock(),
                                     "homeassistant.const": SimpleNamespace(CONF_PASSWORD="password"),
                                     "homeassistant.helpers": SimpleNamespace(entity_registry=er)}):
            migration = importlib.import_module("reefmanager.registry_cleanup")
            migration.migrate_entities(hass, entry)
            hass.config_entries.async_update_entry.assert_called_once_with(
                entry, data={"host": "192.168.1.1", "kh_port": 0})
            removed = er.async_get.return_value.async_remove.call_args_list
            self.assertEqual([x.args[0] for x in removed], obsolete)


if __name__ == "__main__":
    unittest.main(verbosity=2)

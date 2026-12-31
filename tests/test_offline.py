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


if __name__ == "__main__":
    unittest.main(verbosity=2)

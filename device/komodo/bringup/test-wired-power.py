#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline fixtures for wired-power.py."""

import json
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

spec = spec_from_file_location("wired", Path(__file__).with_name("wired-power.py"))
wired = module_from_spec(spec)
spec.loader.exec_module(wired)


def populate(path, **fields):
    path.mkdir(parents=True, exist_ok=True)
    for name, value in fields.items():
        (path / name).write_text(f"{value}\n")


class Meter(unittest.TestCase):
    def setUp(self):
        space = TemporaryDirectory()
        self.addCleanup(space.cleanup)
        root = Path(space.name)
        wired.BOARD = root / "compatible"
        wired.BOARD.write_bytes(b"google,zumapro-komodo\0google,zumapro\0")
        wired.SUPPLIES = root / "supplies"
        wired.UDC = root / "udc"
        self.source = wired.SUPPLIES / "tcpm-source-psy-hidden"
        self.gauge = wired.SUPPLIES / "max77779-battery"
        self.charger = wired.SUPPLIES / "max77779-charger"
        populate(self.gauge, voltage_now=4000000, current_avg=1200000, temp=314,
                 capacity=12, status="Charging", serial_number="hidden")
        populate(self.charger, online=1, input_current_limit=2000000,
                 constant_charge_current=1933000, charge_type="Fast")

    def test_board(self):
        wired.BOARD.write_bytes(b"google,zumapro-komodo-test\0")
        with self.assertRaises(ValueError):
            wired.sample()
        wired.BOARD.unlink()
        with self.assertRaises(OSError):
            wired.sample()

    def test_no_tcpm(self):
        frame = wired.sample()
        self.assertEqual(frame["mode"], "no-tcpm")
        self.assertEqual(wired.analyze([(0, frame), (5, frame)])["mean_battery_w"], 4.8)
        self.assertNotIn("hidden", json.dumps(frame))
        populate(self.charger, online=0)
        frame = wired.sample()
        result = wired.analyze([(0, frame), (5, frame)])
        self.assertIsNone(result["mean_battery_w"])
        self.assertEqual(result["quality"], "not-charging")

    def test_modes(self):
        for online, uv, expected in [
            (0, 5000000, "offline"), (1, 5000000, "5V-typec-or-pd"),
            (1, 9000000, "9V-fixed-reported"), (1, 12000000, "other-fixed"),
            (2, 9450000, "pps"), (3, 12000000, "spr-avs"),
            (1, -1, "unknown"), (8, 9000000, "unknown"),
        ]:
            populate(self.source, online=online, voltage_now=uv, current_now=2200000)
            frame = wired.sample()
            self.assertEqual(frame["mode"], expected)
            self.assertNotIn("hidden", json.dumps(frame))
        populate(self.source, online=1, current_now="bad")
        self.assertEqual(wired.sample()["mode"], "unknown")
        (wired.SUPPLIES / "tcpm-source-psy-extra").mkdir()
        self.assertEqual(wired.sample()["mode"], "ambiguous")

    def test_unreported_default_limit(self):
        populate(self.source, online=1, voltage_now=5000000, current_now=0)
        first = wired.sample()
        self.assertEqual(first["mode"], "5V-limit-unreported")
        self.assertEqual(first["tcpm_uv"], 5000000)
        self.assertIsNone(first["tcpm_limit_ua"])
        result = wired.analyze([(0, first), (5, first)])
        self.assertEqual(result["quality"], "battery-only")
        self.assertEqual(result["mean_battery_w"], 4.8)
        populate(self.source, current_now=500000)
        self.assertIsNone(wired.analyze([(0, first), (5, wired.sample())])["mean_battery_w"])
        (self.source / "current_now").unlink()
        self.assertEqual(wired.sample()["mode"], "unknown")
        for online, uv, ua in [(1, 9000000, 0), (2, 5000000, 0), (3, 5000000, 0),
                               (1, 5000000, -1), (1, 5000000, "bad")]:
            populate(self.source, online=online, voltage_now=uv, current_now=ua)
            self.assertEqual(wired.sample()["mode"], "unknown")

    def test_battery_only(self):
        populate(self.source, online=1, voltage_now=9000000, current_now=2200000)
        frame = wired.sample()
        zero = dict(frame, current_avg=0)
        result = wired.analyze([(0, frame), (2, frame), (6, zero)])
        self.assertEqual(result["mean_battery_w"], 3.2)
        self.assertEqual(result["peak_temp_c"], 31.4)
        loss = dict(frame, current_avg=-100000)
        self.assertEqual(wired.analyze([(0, loss), (4, loss)])["mean_battery_w"], -0.4)

    def test_transitions(self):
        frame = wired.sample()
        for key, value in [
            ("mode", "changed"), ("online", 0), ("tcpm_uv", 5000000),
            ("tcpm_limit_ua", 1500000), ("input_limit_ua", 500000),
            ("charge_setting_ua", 1000000), ("udc", "configured"),
            ("status", "Full"), ("voltage_now", None), ("current_avg", None),
            ("capacity", 101), ("temp", None),
        ]:
            with self.subTest(key=key):
                other = dict(frame, **{key: value})
                result = wired.analyze([(0, frame), (5, other), (10, frame)])
                self.assertIsNone(result["mean_battery_w"])
        for end in (0, -1, 9):
            self.assertEqual(wired.analyze([(0, frame), (end, frame)])["quality"], "time-gap")
        with patch.object(wired, "port", side_effect=[wired.port(), ("offline", None, None)]):
            self.assertEqual(wired.sample(), {"mode": "changed"})

    def test_redaction(self):
        populate(self.gauge, status="hidden", current_avg="hidden")
        populate(wired.UDC / "hidden", state="hidden")
        self.assertNotIn("hidden", json.dumps(wired.sample()))

    def test_minute(self):
        with patch.object(wired.time, "sleep") as sleep, \
                patch.object(wired.time, "CLOCK_BOOTTIME", 7, create=True), \
                patch.object(wired.time, "clock_gettime", side_effect=range(0, 61, 5)):
            result = wired.measure()
        self.assertEqual(sleep.call_count, 12)
        self.assertEqual(result["seconds"], 60)
        self.assertEqual(result["samples"], 13)
        self.assertEqual(result["mean_battery_w"], 4.8)


if __name__ == "__main__":
    unittest.main()

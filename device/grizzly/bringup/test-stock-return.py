#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay Mac USB and bootloader responses. No connected hardware required."""

import contextlib
import io
import json
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

WATCH = runpy.run_path(str(Path(__file__).with_name("observe-stock-return.py")))
USB = WATCH["USB"]


def dump(tries, slot="b"):
    return f"""(bootloader) serialno:private_id
(bootloader) product:grizzly
(bootloader) is-userspace:no
(bootloader) current-slot:{slot}
(bootloader) slot-retry-count:a:3
(bootloader) slot-retry-count:b:{tries}
(bootloader) slot-successful:b:no
(bootloader) slot-unbootable:b:no
(bootloader) enter-reason:vol down pressed
(bootloader) other:private_data
"""


class Replay(unittest.TestCase):
    def replay(self, states, reply=None, initial=None, tick=1):
        self.now = 0
        self.step = -1
        self.reads = 0
        self.alerts = io.StringIO()

        def sleep(_):
            self.now += tick

        def run(cmd, **kwargs):
            self.assertLessEqual(kwargs["timeout"], 4)
            if cmd == ["fastboot", "devices"]:
                self.step += 1
                self.state = states[min(self.step, len(states)-1)]
                response = "another_device\tfastboot\n"
                if self.state == "F":
                    response += "private_id\tfastboot\n"
            elif cmd == ["fastboot", "-s", "private_id", "getvar", "all"]:
                self.reads += 1
                self.assertLessEqual(self.reads, 2)
                response = (initial or dump(3)) if self.reads == 1 else (reply or dump(2))
                if response == "timeout":
                    raise subprocess.TimeoutExpired(cmd, 4)
            else:
                self.assertEqual(cmd[0], "/usr/sbin/ioreg")
                if self.state == "E":
                    raise subprocess.TimeoutExpired(cmd, 2)
                fixture = {"USB Product Name": USB["USB_PRODUCT"],
                           "USB Serial Number": USB["USB_SERIAL"],
                           "IOObjectClass": "IOUSBHostDevice"}
                if self.state == "P":
                    fixture.pop("USB Serial Number")
                registry = [{"IOObjectClass": "IOUSBHostDevice"}]
                if self.state in "UPM":
                    registry += [fixture] * (2 if self.state == "M" else 1)
                response = plistlib.dumps(registry)
            return subprocess.CompletedProcess(cmd, 0, stdout=response, stderr="")

        with tempfile.TemporaryDirectory() as folder, \
                patch.object(subprocess, "run", run), \
                patch.object(WATCH["time"], "monotonic", lambda: self.now), \
                patch.object(WATCH["time"], "sleep", sleep), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(self.alerts):
            path = Path(folder) / "events"
            staged = Path(folder) / "staged"
            staged.write_text(dump(3, "a"))
            with patch.object(sys, "argv", ["watch", str(staged), str(path)]):
                result = WATCH["main"]()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                USB["open_observation"](path)
            data = path.read_text()
            self.assertNotIn("private_", data)
            self.rows = [json.loads(line) for line in data.splitlines()]
            self.events = [row["event"] for row in self.rows if row["event"] != "sample"]
            return result

    def test_return(self):
        self.assertEqual(self.replay("FF--UU--F"), 0)
        self.assertEqual(self.events, ["armed", "fastboot_departed", "fixture_seen",
                                      "fixture_detached", "fastboot_seen", "one_b_try"])
        self.assertEqual(self.rows[-1]["slot-retry-count:b"], "2")
        self.assertEqual(self.rows[-1]["slot-retry-count:a"], "3")

    def test_reentry(self):
        self.assertEqual(self.replay("F--U-U-F", dump(1)), 1)
        self.assertIn("possible_b_reentry", self.events)
        self.assertIn("extra_b_try", self.events)
        self.assertEqual(self.replay("F--U-F", dump(1)), 1)
        self.assertIn("extra_b_try", self.events)
        self.assertEqual(self.replay("F--U-U-F"), 1)

    def test_last_try_warning_without_usb_reappearance(self):
        for reason in ("DBL request", "vol down pressed", "private_data"):
            reply = dump(1).replace("vol down pressed", reason)
            self.assertEqual(self.replay("F--U-F", reply), 1)
            self.assertEqual(self.reads, 2)
            self.assertIn("extra_b_try", self.events)
            self.assertIn("Select and verify stock A immediately", self.alerts.getvalue())
            self.assertNotIn("private_", self.alerts.getvalue())
        reply = dump(2).replace("vol down pressed", "DBL request")
        self.assertEqual(self.replay("F--U-F", reply), 1)
        self.assertEqual(self.rows[-2]["enter-reason"], "dbl request")
        self.assertEqual(self.events[-1], "inconclusive")
        self.assertEqual(self.alerts.getvalue(), "")

    def test_incomplete(self):
        for states in ("F--F", "F--M-F", "F--PU-F", "F--UEU-F"):
            self.assertEqual(self.replay(states), 1)
            self.assertNotIn("possible_b_reentry", self.events)
        for reply in ("timeout", dump(2).replace("private_id", "other"),
                      dump(2) + "slot-retry-count:b:1\n", "incomplete"):
            self.assertEqual(self.replay("F--U-F", reply), 1)
            self.assertEqual(self.events[-1], "capture_failed")
        for reply in (dump(3), dump(2, "a")):
            self.assertEqual(self.replay("F--U-F", reply), 1)

    def test_odd_reason_keeps_counters(self):
        reply = dump(2).replace("vol down pressed", "private_data")
        self.assertEqual(self.replay("F--U-F", reply), 1)
        self.assertEqual(self.rows[-2]["slot-retry-count:b"], "2")
        self.assertEqual(self.rows[-2]["enter-reason"], "unknown")
        self.assertEqual(self.events[-1], "inconclusive")

    def test_deadlines(self):
        self.assertEqual(self.replay("F", tick=10), 1)
        self.assertEqual(self.events[-1], "departure_timeout")
        self.assertEqual(self.reads, 1)
        self.assertEqual(self.replay("F--U", tick=10), 1)
        self.assertIn("late_fixture_visible", self.events)
        self.assertEqual(self.events[-1], "return_timeout")
        self.assertEqual(self.reads, 1)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests. All device nodes and regulator data are fixtures."""
import configparser
from pathlib import Path
import runpy
from unittest.mock import patch
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
trial = runpy.run_path(str(HERE / "blank-idle.py"))["trial"]
check = runpy.run_path(str(HERE / "lens-idle.py"))["check"]


class PowerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.board = self.root / "compatible"
        self.board.write_bytes(b"google,zumapro-komodo\0google,zumapro\0")
        self.param = self.root / "screen_off"
        self.param.write_text("0\n")
        quiet = patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)

    def test_read_only_and_existing_modes(self):
        for value, seconds in (("0", None), ("1", 30), ("2", 30)):
            self.param.write_text(value + "\n")
            trial(self.board, self.param, seconds, self.fail)
            self.assertEqual(self.param.read_text(), value + "\n")

    def test_refuse_wrong_board_unknown_mode_and_symlink(self):
        self.param.write_text("3\n")
        with self.assertRaises(ValueError):
            trial(self.board, self.param, 30, self.fail)
        link = self.root / "link"
        link.symlink_to(self.param)
        with self.assertRaises(OSError):
            trial(self.board, link, 30, self.fail)
        self.board.write_bytes(b"google,zumapro-komodo-test\0")
        self.param.write_text("0\n")
        with self.assertRaises(ValueError):
            trial(self.board, self.param, 30, self.fail)
        self.assertEqual(self.param.read_text(), "0\n")

    def test_restore_on_timeout_and_interrupt(self):
        def waiting(seconds):
            self.assertEqual(seconds, 30)
            self.assertEqual(self.param.read_text(), "1\n")
            with self.assertRaises(BlockingIOError):
                trial(self.board, self.param, 1, self.fail)

        def interrupted(seconds):
            waiting(seconds)
            raise KeyboardInterrupt

        trial(self.board, self.param, 30, waiting)
        self.assertEqual(self.param.read_text(), "0\n")
        with self.assertRaises(KeyboardInterrupt):
            trial(self.board, self.param, 30, interrupted)
        self.assertEqual(self.param.read_text(), "0\n")

    def test_respect_changed_mode(self):
        trial(self.board, self.param, 30, lambda _: self.param.write_text("2\n"))
        self.assertEqual(self.param.read_text(), "2\n")

    def lenses(self):
        driver = self.root / "bus/i2c/drivers/ak7375"
        for name in ("1-000c", "2-000f"):
            power = driver / name / "power"
            power.mkdir(parents=True)
            for key, value in dict(control="auto", runtime_usage="0", runtime_enabled="enabled",
                                   runtime_status="suspended").items():
                (power / key).write_text(value + "\n")
        summary = self.root / "kernel/debug/regulator/regulator_summary"
        summary.parent.mkdir(parents=True)
        summary.write_text("rail 3 1\n   1-000c-vdd 0 0mA\n   1-000c-vio 0 0mA\n"
                           "   2-000f-vdd 0 0mA\n   2-000f-vio 0 0mA\n")
        return summary, power

    def test_per_consumer_leak(self):
        summary, _ = self.lenses()
        self.assertFalse(check(self.root))
        summary.write_text(summary.read_text().replace("-vio 0", "-vio 1"))
        self.assertTrue(check(self.root))

    def test_reject_busy_missing_or_duplicate(self):
        summary, power = self.lenses()
        clean = summary.read_text()
        for text in ("", clean + "2-000f-vdd 0\n", clean.replace("-vdd 0", "-vdd ?")):
            summary.write_text(text)
            with self.assertRaises(ValueError):
                check(self.root)
        summary.write_text(clean)
        (power / "runtime_usage").write_text("1\n")
        with self.assertRaises(ValueError):
            check(self.root)

    def test_wifi_default_is_scoped(self):
        conf = configparser.ConfigParser()
        conf.read(HERE / "zz-komodo-wifi-powersave.conf")
        self.assertEqual(conf.sections(), ["connection-komodo-internal-wifi"])
        self.assertEqual(dict(conf[conf.sections()[0]]),
                         {"match-device": "interface-name:wlp1s0", "wifi.powersave": "3"})


if __name__ == "__main__":
    unittest.main()

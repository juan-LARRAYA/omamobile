#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the hook on a synthetic device tree and sysfs, never on the host."""
import contextlib
import io
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

hook = runpy.run_path(str(Path(__file__).with_name('komodo-wifi-sleep')))
HOST = hook['HOST']


class WifiSleep(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dt = self.root / 'sys/firmware/devicetree/base'
        node = self.dt / 'soc/pcie@13120000'
        node.mkdir(parents=True)
        (node / 'compatible').write_bytes(b'google,zumapro-pcie\0google,zuma-pcie\0')
        (self.dt / 'compatible').write_bytes(b'google,zumapro-komodo\0google,zumapro\0')
        (self.root / 'run').mkdir()
        self.marker = self.root / 'run/komodo-wifi-sleep.pending'
        bus = self.root / 'sys/bus'
        self.driver = bus / 'platform/drivers/gs201-pcie'
        self.driver.mkdir(parents=True)
        self.port = bus / 'platform/devices' / HOST
        self.card = self.port / 'pci0000:00/0000:00:00.0/0000:01:00.0'
        self.radio = self.card / 'ieee80211/phy2/rfkill7'
        self.radio.mkdir(parents=True)
        (self.port / 'of_node').symlink_to(node)
        self.bound = self.port / 'driver'
        self.bound.symlink_to(self.driver)
        wifi = bus / 'pci/drivers/brcmfmac'
        wifi.mkdir(parents=True)
        (self.card / 'driver').symlink_to(wifi)
        for name, value in [('class', '0x028000'), ('vendor', '0x14e4'), ('device', '0x4438')]:
            (self.card / name).write_text(value + '\n')
        for name, value in [('type', 'wlan'), ('soft', '0'), ('hard', '0')]:
            (self.radio / name).write_text(value + '\n')

    def invoke(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            hook['handle'](list(args), self.root)
        return output.getvalue()

    def transition(self, driver, action):
        self.assertEqual(driver, self.driver)
        self.assertTrue(self.marker.is_dir())
        hook['set_binding'](driver, action)
        self.assertEqual((driver / action).read_text(), '13120000.pcie\n')
        if action == 'unbind':
            self.bound.unlink()
        else:
            self.bound.symlink_to(driver)

    def test_pre_post_and_repeated_calls(self):
        self.assertIn('eligible', self.invoke('check'))
        self.assertEqual(list(self.driver.iterdir()), [])
        with patch.dict(hook['handle'].__globals__, set_binding=self.transition):
            self.invoke('pre', 'suspend')
            self.assertFalse(self.bound.exists())
            self.assertIn('skipped: a restore is pending', self.invoke('pre', 'suspend'))
            # PCI children disappear when the host is detached.
            self.card.rename(self.root / 'gone')
            self.invoke('post', 'suspend')
            self.assertEqual(self.invoke('post', 'suspend'), '')
        self.assertTrue(self.bound.exists())
        self.assertFalse(self.marker.exists())

    def test_no_writes_on_wrong_hardware_or_radio_block(self):
        for path, bad, reason in [
                (self.dt / 'compatible', 'google,zumapro-komodo-test', 'not a Komodo'),
                (self.port / 'of_node/compatible', 'google,zuma-pcie', 'not zumapro-pcie'),
                (self.radio / 'type', 'bluetooth', 'bluetooth'), (self.radio / 'soft', '1', 'soft 1'),
                (self.radio / 'hard', '1', 'hard 1'), (self.card / 'vendor', '0x0000', 'unexpected radio'),
                (self.card / 'device', '0x4431', 'unexpected radio'),
                (self.card / 'class', '0x000000', 'unexpected radio')]:
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_text(bad)
                for args in (['check'], ['pre', 'suspend']):
                    output = self.invoke(*args)
                    self.assertIn('Komodo Wi-Fi host skipped: ', output)
                    self.assertIn(reason, output)
                self.assertFalse(self.marker.exists())
                path.write_bytes(original)
        self.assertEqual(list(self.driver.iterdir()), [])

    def test_extra_device_and_unexpected_driver(self):
        other = self.card.parent / '0000:01:01.0'
        other.mkdir()
        (other / 'vendor').touch()
        self.assertIn('2 PCI endpoints', self.invoke('pre', 'suspend'))
        (other / 'vendor').unlink()
        (self.card / 'driver').unlink()
        self.assertIn('not bound to brcmfmac', self.invoke('pre', 'suspend'))
        self.assertEqual(list(self.driver.iterdir()), [])

    def test_no_unowned_rebind_or_other_sleep(self):
        self.invoke('pre', 'hibernate')
        self.invoke('pre', 'suspend-then-hibernate')
        self.bound.unlink()
        self.assertIn('not bound to gs201-pcie', self.invoke('pre', 'suspend'))
        self.assertEqual(self.invoke('post', 'suspend'), '')
        self.assertEqual(list(self.driver.iterdir()), [])
        self.assertFalse(self.marker.exists())

    def test_unchanged_driver_on_write_failure(self):
        with self.assertRaises(RuntimeError):
            self.invoke('pre', 'suspend')
        self.assertFalse(self.marker.exists())
        self.invoke('post', 'suspend')
        self.assertFalse((self.driver / 'bind').exists())

    def test_failed_post_can_be_retried(self):
        self.marker.mkdir()
        self.bound.unlink()
        with self.assertRaises(RuntimeError):
            self.invoke('post', 'suspend')
        self.assertTrue(self.marker.is_dir())
        with patch.dict(hook['handle'].__globals__, set_binding=self.transition):
            self.invoke('post', 'suspend')
        self.assertFalse(self.marker.exists())

    def test_external_rebind(self):
        self.marker.mkdir()
        self.invoke('post', 'suspend')
        self.assertFalse(self.marker.exists())
        self.assertEqual(list(self.driver.iterdir()), [])


if __name__ == '__main__':
    unittest.main()

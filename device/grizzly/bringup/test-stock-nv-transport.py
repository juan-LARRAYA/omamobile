#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline framing tests for the guarded Grizzly NV USB host."""

from pathlib import Path
from contextlib import ExitStack
from contextlib import redirect_stderr
from io import StringIO
import runpy
import socket
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest import mock


TRANSPORT = runpy.run_path(str(Path(__file__).with_name("stock-nv-transport.py")))
SYNC_REQUEST = b"NV1 SHA256 __grizzly_sync__\n" * 3
SYNC_REPLY = b"NV1 ERR LABEL\n" * 3


class SerialRecoveryTest(unittest.TestCase):
    def test_initial_failure_reports_stage_without_private_exception_text(self):
        def discovery_failure(*_args):
            raise OSError("private device path and identifier")

        report = StringIO()
        with TemporaryDirectory() as directory, \
             mock.patch.object(TRANSPORT["runpy"], "run_path",
                               return_value={"wait_for_port": discovery_failure}), \
             redirect_stderr(report):
            with self.assertRaises(OSError):
                TRANSPORT["serve"](str(Path(directory).resolve() / "bridge.sock"),
                                   None, 1)
        self.assertIn("stage=discovery class=OSError", report.getvalue())
        self.assertNotIn("private device", report.getvalue())

    def test_discards_stale_binary_reply_before_three_markers(self):
        with ExitStack() as stack:
            host, phone = socket.socketpair()
            stack.enter_context(host)
            stack.enter_context(phone)
            host.setblocking(False)
            observed = []

            def answer():
                request = bytearray()
                while len(request) < len(SYNC_REQUEST):
                    request.extend(phone.recv(len(SYNC_REQUEST) - len(request)))
                observed.append(bytes(request))
                phone.sendall(b"\xff\x00NV1 ERR LABEL\n" * 1024 + b"\x00" + SYNC_REPLY)

            worker = threading.Thread(target=answer)
            worker.start()
            discarded = TRANSPORT["resynchronize_serial"](
                host.fileno(), time.monotonic() + 5)
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(observed, [SYNC_REQUEST])
            self.assertGreater(discarded, len(SYNC_REPLY))

    def test_closed_phone_does_not_claim_resynchronization(self):
        with ExitStack() as stack:
            host, phone = socket.socketpair()
            stack.enter_context(host)
            stack.enter_context(phone)
            host.setblocking(False)
            phone.close()
            with self.assertRaises((BrokenPipeError, TRANSPORT["TransportError"])):
                TRANSPORT["resynchronize_serial"](
                    host.fileno(), time.monotonic() + 1)

    def test_backup_waits_for_bounded_serial_recovery(self):
        attempts = 0

        def delayed_recovery(_path, _request):
            nonlocal attempts
            attempts += 1
            if attempts <= 6:
                raise TRANSPORT["TransportError"]("serial recovering")
            return b"recovered"

        backup_request = TRANSPORT["backup_request"]
        with mock.patch.dict(backup_request.__globals__,
                             request_local=delayed_recovery), \
             mock.patch.object(time, "sleep", return_value=None):
            self.assertEqual(backup_request("fake", "READ", "modem_a", 0, 512),
                             b"recovered")
        self.assertEqual(attempts, 7)


class StoreTest(unittest.TestCase):
    def setUp(self):
        import os
        import hashlib
        self.sha = hashlib.sha256
        stack = ExitStack()
        self.addCleanup(stack.close)
        old = os.umask(0o077)
        stack.callback(os.umask, old)
        self.root = Path(stack.enter_context(TemporaryDirectory())).resolve()
        self.store = self.root / "nv-modem-store"
        self.store.mkdir()
        self.nv = runpy.run_path(str(Path(__file__).with_name("stock-nv-store.py")))
        self.data = {k: bytes([i])*512 for i, k in enumerate(self.nv["SIZES"])}
        self.data["modem_b"] = self.data["modem_a"]
        self.nv["SIZES"].update(dict.fromkeys(self.data, 512))
        self.probe = TRANSPORT["COMPATIBLE"] + b"".join(
            f"{k} sda{i} block 1 0 512\n".encode() for i, k in enumerate(self.data, 1))
        self.calls = []
        self.failure = None
        self.capture = TRANSPORT["shared_backup"]
        stack.enter_context(mock.patch.dict(self.capture.__globals__, backup_request=self.request))
        stack.enter_context(mock.patch.object(runpy, "run_path", return_value=self.nv))
        stack.enter_context(mock.patch.object(self.nv["preflight"].__globals__["shutil"],
                                              "disk_usage", return_value=mock.Mock(free=20_000_000_000)))
        stack.enter_context(redirect_stderr(StringIO()))

    def request(self, _path, op, label=None, *args):
        self.calls.append((op, label))
        if self.failure:
            self.failure(op, label)
        if op == "PROBE":
            return self.probe
        if op == "SHA256":
            return (self.sha(self.data[label]).hexdigest() + "\n").encode()
        self.assertEqual((op, args), ("READ", (0, 512)))
        return self.data[label]

    def take(self, name):
        dest = self.root / name
        self.calls.clear()
        self.capture(None, dest, self.store)
        return dest

    def test_cold_warm_changed_and_recovery(self):
        first = self.take("first")
        self.assertEqual(len(list(self.store.glob("*/modem.img"))), 1)
        self.assertFalse((first / "modem_a.img").exists())
        self.take("second")
        for label in self.data:
            self.assertEqual(self.calls.count(("SHA256", label)), 1)
            self.assertEqual(self.calls.count(("READ", label)), int(label not in self.nv["MODEMS"]))
        self.data["modem_b"] = b"x"*512
        third = self.take("third")
        self.assertEqual(len(list(self.store.glob("*/modem.img"))), 2)
        self.nv["verify"](first, self.store)
        self.nv["convert"](third, self.root / "recovered", self.store, False)
        for k, body in self.data.items():
            self.assertEqual((self.root / "recovered" / (k+".img")).read_bytes(), body)

    def test_no_digest_stops_on_miss_hit_and_small_partition(self):
        for name, target in (("cold", "modem_a"), ("warm", "modem_b"), ("small", "persist")):
            def refuse(op, label):
                if op == "SHA256" and label == target:
                    raise TRANSPORT["DeviceRejected"]("unavailable")
            self.failure = refuse
            with self.assertRaises(TRANSPORT["DeviceRejected"]):
                self.take(name)
            self.assertNotIn(("READ", target), self.calls)
            self.assertFalse((self.root / name / "NV-BACKUP").exists())
            self.failure = None
            if name == "cold":
                self.take("seed")

    def test_invalid_digest_stops_first_use_without_publication(self):
        full, compact = self.root / "full", self.root / "compact"

        def invalid(*args):
            if args[1:3] == ("SHA256", "modem_b"):
                return b"not a digest"
            return self.request(*args)

        with mock.patch.dict(self.capture.__globals__, backup_request=invalid):
            with self.assertRaises(TRANSPORT["TransportError"]):
                self.capture(None, compact, self.store, full)
        self.assertFalse((full / "NV-BACKUP").exists())
        self.assertFalse(compact.exists())
        self.assertFalse(list(self.store.glob("*/modem.img")))

    def test_interrupted_store_write_can_retry_same_digest(self):
        digest = self.sha(self.data["modem_a"]).hexdigest()
        path = self.store / digest / "modem.img"

        def partial():
            yield self.data["modem_a"][:256]
            self.assertFalse(path.exists())
            raise OSError("connection lost")

        with self.assertRaises(OSError):
            self.nv["cache"](self.store, digest, 512, partial)
        self.assertFalse(path.exists())
        self.take("retry")
        self.assertEqual(path.read_bytes(), self.data["modem_a"])

    def test_first_use_always_reads_both_modems(self):
        self.take("seed")
        self.calls.clear()
        full, compact = self.root / "full", self.root / "compact"
        self.capture(None, compact, self.store, full)
        for label in self.data:
            self.assertEqual(self.calls.count(("READ", label)), 1)
            self.assertEqual(self.calls.count(("SHA256", label)), 1)
        self.assertEqual(self.nv["verify"](full)[1], self.nv["verify"](compact, self.store)[1])
        self.assertEqual(len(list(full.glob("*.img"))), 9)
        self.assertEqual(len(list(compact.glob("*.img"))), 7)
        with self.assertRaises(TRANSPORT["TransportError"]):
            self.capture(None, self.root / "new", self.store, full)

    def test_corrupt_store_stops_capture_and_recovery(self):
        dest = self.take("backup")
        next(self.store.glob("*/modem.img")).write_bytes(b"!"*512)
        with self.assertRaises(ValueError):
            self.take("next")
        with self.assertRaises(ValueError):
            self.nv["convert"](dest, self.root / "restore", self.store, False)
        self.assertFalse((self.root / "restore").exists())

    def test_bad_inventory_and_manifests(self):
        for i, (name, old, new) in enumerate((
                ("partitions.txt", "ro=1", "ro=0"), ("partitions.txt", "mounted=0", "mounted=1"),
                ("NV-BACKUP", "nv-modem-store/", "../"), ("SHA256SUMS", "modem_a", "modem_b"))):
            dest = self.take(str(i))
            path = dest / name
            path.write_text(path.read_text().replace(old, new))
            with self.assertRaises(ValueError):
                self.nv["verify"](dest, self.store)
        dest = self.take("small")
        (dest / "persist.img").write_bytes(b"x"*512)
        with self.assertRaises(ValueError):
            self.nv["verify"](dest, self.store)

    def test_missing_and_linked_store(self):
        dest = self.take("ok")
        wrong = self.root / "other"
        wrong.mkdir()
        image = next(self.store.glob("*/modem.img"))
        with self.assertRaises(OSError):
            self.nv["verify"](dest, wrong)
        (wrong / image.parent.name).symlink_to(image.parent)
        with self.assertRaises(ValueError):
            self.nv["verify"](dest, wrong)

    def test_interruption_and_guard_change(self):
        def stop(op, label):
            if op == "READ" and label == "modem_a":
                raise OSError("interrupted")
        self.failure = stop
        with self.assertRaises(OSError):
            self.take("interrupted")
        self.assertFalse((self.root / "interrupted/NV-BACKUP").exists())

        def change(op, label):
            if op == "PROBE" and len(self.calls) > 1:
                self.probe = self.probe.replace(b"sda1 ", b"sde1 ")
        self.store = self.root / "another"
        self.store.mkdir()
        self.failure = change
        with self.assertRaises(TRANSPORT["TransportError"]):
            self.take("changed")
        self.assertFalse((self.root / "changed/NV-BACKUP").exists())

    def test_compact_round_trip_and_refuse_overwrite(self):
        src = self.take("original")
        full = self.root / "full"
        compact = self.root / "compact"
        self.nv["convert"](src, full, self.store, False)
        self.nv["convert"](full, compact, self.store, True)
        self.assertEqual(self.nv["verify"](compact, self.store)[1],
                         self.nv["verify"](full)[1])
        with self.assertRaises(FileExistsError):
            self.nv["convert"](src, full, self.store, False)

    def test_changed_during_copy(self):
        def changed(op, label):
            if op == "READ" and label == "modem_a":
                self.data[label] = b"q"*512
        self.failure = changed
        with self.assertRaises(ValueError):
            self.take("mismatch")
        self.assertFalse((self.root / "mismatch/NV-BACKUP").exists())
        self.assertFalse(list(self.store.glob("*/modem.img")))

    def test_low_disk_before_probe(self):
        self.nv["preflight"].__globals__["shutil"].disk_usage.return_value.free = 19_999_999_999
        with self.assertRaisesRegex(ValueError, "20 GB"):
            self.take("low")
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main()

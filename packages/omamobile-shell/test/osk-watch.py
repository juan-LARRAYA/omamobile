#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for bin/omamobile-osk-watch on a private session bus (test/all runs
it under dbus-run-session) against a fake sm.puri.OSK0 keyboard: initial false
without a keyboard, show/hide/duplicate suppression, unrelated properties,
invalidation, keyboard leaving and returning visible, clean exit on SIGTERM
and broken pipe, and child cleanup on SIGKILL with no leftover gdbus child."""

import os
import select
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "bin", "omamobile-osk-watch")
failures = 0


def check(name, condition, detail=""):
    global failures
    print("%s - osk watch: %s%s" % (
        "ok" if condition else "not ok", name, "" if condition else "  # " + str(detail)))
    if not condition:
        failures += 1


def read_line(proc, timeout=3.0):
    r, _, _ = select.select([proc.stdout], [], [], timeout)
    if not r:
        return None
    line = proc.stdout.readline()
    return line.rstrip("\n") if line else None


def no_extra_line(proc, wait=0.25):
    r, _, _ = select.select([proc.stdout], [], [], wait)
    if not r:
        return None
    line = proc.stdout.readline()
    return line.rstrip("\n") if line else ""


def child_pids(ppid):
    res = subprocess.run(
        ["ps", "-o", "pid=", "--ppid", str(ppid)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    return [int(x) for x in res.stdout.split() if x.strip()]


def pid_alive(pid):
    try:
        with open("/proc/%d/stat" % pid, "r") as f:
            stat = f.read()
    except (FileNotFoundError, ProcessLookupError):
        return False
    rparen = stat.rfind(")")
    if rparen == -1:
        return False
    fields = stat[rparen + 1:].split()
    return bool(fields) and fields[0] not in ("Z", "X", "x")


def wait_gone(pids, timeout=2.0):
    deadline = time.monotonic() + timeout
    while True:
        alive = [pid for pid in pids if pid_alive(pid)]
        if not alive or time.monotonic() >= deadline:
            return alive
        time.sleep(0.05)


FAKE_OSK = r'''
import sys, dbus, dbus.service, dbus.mainloop.glib
from gi.repository import GLib

dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
NAME = "sm.puri.OSK0"
PATH = "/sm/puri/OSK0"
IFACE = "sm.puri.OSK0"

class Osk(dbus.service.Object):
    def __init__(self, bus, initial):
        super().__init__(bus, PATH)
        self.visible = bool(initial)

    @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="ss", out_signature="v")
    def Get(self, iface, prop):
        if iface == IFACE and prop == "Visible":
            return dbus.Boolean(self.visible)
        raise dbus.exceptions.DBusException("unknown property")

    @dbus.service.signal(dbus.PROPERTIES_IFACE, signature="sa{sv}as")
    def PropertiesChanged(self, iface, changed, invalidated):
        pass

    @dbus.service.method("org.test.OskControl", in_signature="s")
    def Do(self, cmd):
        if cmd == "show":
            self.visible = True
            self.PropertiesChanged(IFACE, {"Visible": dbus.Boolean(True)}, [])
        elif cmd == "hide":
            self.visible = False
            self.PropertiesChanged(IFACE, {"Visible": dbus.Boolean(False)}, [])
        elif cmd == "other":
            self.PropertiesChanged(IFACE, {"Layout": dbus.String("us")}, [])
        elif cmd == "invalidate-true":
            self.visible = True
            self.PropertiesChanged(IFACE, {}, ["Visible"])
        elif cmd == "quit":
            GLib.idle_add(loop.quit)

initial = (sys.argv[1] == "true") if len(sys.argv) > 1 else False
bus = dbus.SessionBus()
bus_name = dbus.service.BusName(NAME, bus)
osk = Osk(bus, initial)
sys.stdout.write("ready\n")
sys.stdout.flush()
loop = GLib.MainLoop()
loop.run()
'''


def start_fake(initial=False):
    p = subprocess.Popen(
        [sys.executable, "-u", "-c", FAKE_OSK, "true" if initial else "false"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    line = read_line(p, timeout=5.0)
    assert line == "ready", "fake OSK failed to start: %r / %s" % (line, p.stderr.read())
    return p


def ctrl(cmd):
    import dbus
    bus = dbus.SessionBus()
    obj = bus.get_object("sm.puri.OSK0", "/sm/puri/OSK0", introspect=False)
    obj.Do(cmd, dbus_interface="org.test.OskControl")


def main():
    watch = subprocess.Popen(
        [TOOL], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    fake = None
    try:
        first = read_line(watch)
        check("starts with visible false when no keyboard is on the bus", first == "visible false", first)

        fake = start_fake(initial=False)
        extra = no_extra_line(watch)
        check("keyboard appearing hidden emits no duplicate", extra is None, extra)

        ctrl("show")
        line = read_line(watch)
        check("reports visible true when shown", line == "visible true", line)

        ctrl("show")
        extra = no_extra_line(watch)
        check("suppresses duplicate visible true", extra is None, extra)

        ctrl("other")
        extra = no_extra_line(watch)
        check("ignores unrelated property changes", extra is None, extra)

        ctrl("hide")
        line = read_line(watch)
        check("reports visible false when hidden", line == "visible false", line)

        ctrl("invalidate-true")
        line = read_line(watch)
        check("re-queries when Visible is invalidated", line == "visible true", line)

        ctrl("quit")
        fake.wait(timeout=5)
        fake = None
        line = read_line(watch)
        check("reports visible false when keyboard leaves the bus", line == "visible false", line)

        fake = start_fake(initial=True)
        line = read_line(watch)
        check("reports visible true when keyboard returns already visible", line == "visible true", line)

        children = child_pids(watch.pid)
        watch.terminate()
        rc = watch.wait(timeout=5)
        still_alive = wait_gone(children)
        check("exits cleanly on SIGTERM with no leftover child",
              rc == 0 and bool(children) and not still_alive, (rc, children, still_alive))
        watch = None

        # Broken pipe: closing stdout causes a clean exit on the next event.
        watch2 = subprocess.Popen(
            [TOOL], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        try:
            first2 = read_line(watch2)
            check("starts with visible true when keyboard is already visible", first2 == "visible true", first2)
            children2 = child_pids(watch2.pid)
            watch2.stdout.close()
            ctrl("hide")
            rc2 = watch2.wait(timeout=5)
            still_alive2 = wait_gone(children2)
            check("exits cleanly when stdout closes with no leftover child",
                  rc2 == 0 and bool(children2) and not still_alive2, (rc2, children2, still_alive2))
            watch2 = None
        finally:
            if watch2 is not None:
                watch2.kill()
                watch2.wait()

        # SIGKILL: parent cannot run trap, so pdeathsig must reap the gdbus child.
        watch3 = subprocess.Popen(
            [TOOL], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        try:
            first3 = read_line(watch3)
            children3 = child_pids(watch3.pid)
            watch3.kill()
            watch3.wait(timeout=5)
            still_alive3 = wait_gone(children3)
            check("reaps gdbus child when killed with SIGKILL",
                  first3 == "visible false" and bool(children3) and not still_alive3,
                  (first3, children3, still_alive3))
            watch3 = None
        finally:
            if watch3 is not None:
                watch3.kill()
                watch3.wait()
    finally:
        if watch is not None:
            watch.kill()
            watch.wait()
        if fake is not None:
            fake.kill()
            fake.wait()

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for bin/omamobile-doubletap: the double-tap detector against
synthetic event streams, and the touchscreen found by its capabilities in a
fake /sys (a direct multi-touch device, whatever its name)."""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "bin", "omamobile-doubletap")
failures = 0


def check(name, condition, detail=""):
    global failures
    print("%s - doubletap: %s%s" % ("ok" if condition else "not ok", name, "" if condition else "  # " + str(detail)))
    if not condition:
        failures += 1


loader = importlib.machinery.SourceFileLoader("doubletap", TOOL)
spec = importlib.util.spec_from_loader("doubletap", loader)
dt = importlib.util.module_from_spec(spec)
loader.exec_module(dt)


def tap(t, x, y, length=0.08):
    """A tap's events as a touchscreen with pointer emulation sends them."""
    return [(t, dt.EV_ABS, dt.ABS_MT_POSITION_X, x), (t, dt.EV_ABS, dt.ABS_MT_POSITION_Y, y),
            (t, dt.EV_KEY, dt.BTN_TOUCH, 1), (t + length, dt.EV_KEY, dt.BTN_TOUCH, 0)]


def wakes(*taps):
    d = dt.DoubleTap(150)
    events = [e for group in taps for e in group]
    return sum(1 for e in events if d.feed(*e))


check("two quick taps in one place wake", wakes(tap(10.0, 500, 1000), tap(10.25, 520, 1010)) == 1)
check("a single tap doesn't", wakes(tap(10.0, 500, 1000)) == 0)
check("taps further apart than 400 ms don't", wakes(tap(10.0, 500, 1000), tap(10.6, 500, 1000)) == 0)
check("taps far apart on the screen don't", wakes(tap(10.0, 100, 1000), tap(10.2, 700, 1000)) == 0)
check("a long press then a tap doesn't", wakes(tap(10.0, 500, 1000, length=0.6), tap(10.7, 500, 1000)) == 0)
check("a tap then a long press doesn't", wakes(tap(10.0, 500, 1000), tap(10.2, 500, 1000, length=0.6)) == 0)
check("three quick taps wake once", wakes(tap(10.0, 500, 1000), tap(10.2, 500, 1000), tap(10.4, 500, 1000)) == 1)
check("four quick taps wake twice", wakes(*(tap(10.0 + 0.2 * i, 500, 1000) for i in range(4))) == 2)
check("a swipe doesn't count as a tap", wakes(tap(10.0, 500, 1000, length=0.5), tap(10.6, 500, 1000)) == 0)

check("bitmask reads sysfs words, most significant first",
      dt.bitmask("1 0") == 1 << dt.LONG_BITS and dt.has(dt.bitmask("400 0 0 0 0"), 10 + 4 * dt.LONG_BITS))


def device(root, n, name, props, keys, abs_):
    d = os.path.join(root, "class/input/event%d/device" % n)
    os.makedirs(d + "/capabilities")
    for f, v in (("name", name), ("properties", props), ("capabilities/key", keys), ("capabilities/abs", abs_)):
        with open(os.path.join(d, f), "w") as fh:
            fh.write(v + "\n")


def keys_with(*bits):
    v = 0
    for b in bits:
        v |= 1 << b
    words = []
    while v:
        words.append("%x" % (v & ((1 << dt.LONG_BITS) - 1)))
        v >>= dt.LONG_BITS
    return " ".join(reversed(words)) or "0"


with tempfile.TemporaryDirectory() as root:
    check("no input devices: none", dt.find_touchscreen(root) is None)
    mt = keys_with(dt.ABS_MT_POSITION_X, dt.ABS_MT_POSITION_Y)
    # The power key, a touchpad (multi-touch but not direct), then the
    # touchscreen at event10 (sorted by number, not as text).
    device(root, 0, "gpio-keys", "0", keys_with(116), "0")
    device(root, 2, "touchpad", "1", keys_with(dt.BTN_TOUCH), mt)
    device(root, 10, "any_touch_driver", "2", keys_with(dt.BTN_TOUCH), mt)
    device(root, 11, "second_screen", "2", keys_with(dt.BTN_TOUCH), mt)
    check("the first direct multi-touch device, by number, whatever its name",
          dt.find_touchscreen(root) == "/dev/input/event10", dt.find_touchscreen(root))

with tempfile.TemporaryDirectory() as root:
    device(root, 3, "pen", "2", keys_with(dt.BTN_TOUCH), keys_with(0, 1))
    check("a direct device without multi-touch isn't taken", dt.find_touchscreen(root) is None)


class FakeProximity(dt.Proximity):
    """The sensor proxy's answers, without a bus: has, near, or raises."""

    def __init__(self, has=True, near=False, absent=False):
        super().__init__()
        self.has, self.is_near, self.absent, self.calls = has, near, absent, []

    def _call(self, iface, method, args=None):
        self.calls.append(method)
        if self.absent:
            raise OSError("no net.hadess.SensorProxy")
        return (None,)

    def _get(self, prop):
        if self.absent:
            raise OSError("no net.hadess.SensorProxy")
        return {"HasProximity": self.has, "ProximityNear": self.is_near}[prop]


dt.FRESH = 0   # no wait for the first reading in the tests
p = FakeProximity(near=True)
p.claim()
check("near with a sensor that reads near", p.near() is True)
p.claim()
check("one claim however many touches", p.calls == ["ClaimProximity"], p.calls)
p.release()
check("release ends the claim", p.calls[-1] == "ReleaseProximity" and p.claimed_at is None, p.calls)
p = FakeProximity(near=False)
p.claim()
check("far with a sensor that reads far", p.near() is False)
p = FakeProximity(has=False, near=True)
p.claim()
check("no sensor (HasProximity false): no claim, reads far", p.calls == [] and p.near() is False, p.calls)
p = FakeProximity(absent=True)
p.claim()
check("no sensor proxy: reads far", p.claimed_at is None and p.near() is False)
p.release()

with tempfile.TemporaryDirectory() as root:
    check("no DSI connector: counts as dark", dt.screen_dark(root) is True)
    os.makedirs(root + "/class/drm/card0-DSI-1")
    with open(root + "/class/drm/card0-DSI-1/dpms", "w") as fh:
        fh.write("On\n")
    check("a lit DSI panel isn't dark", dt.screen_dark(root) is False)
    with open(root + "/class/drm/card0-DSI-1/dpms", "w") as fh:
        fh.write("Off\n")
    check("a DSI panel with DPMS off is dark", dt.screen_dark(root) is True)

# The dark-and-unlocked lock only where the screen's state can be told: with
# a DSI connector, not on a machine without one (screen_dark() reads it as
# dark there, for the proximity claim alone).
with tempfile.TemporaryDirectory() as sysfs:
    check("no DSI connector: the dark lock is off", not dt.has_dsi(sysfs))
    os.makedirs(sysfs + "/class/drm/card0-DSI-1")
    open(sysfs + "/class/drm/card0-DSI-1/dpms", "w").write("On\n")
    check("a DSI connector: the dark lock is on", dt.has_dsi(sysfs))
    check("its DPMS On reads lit", not dt.screen_dark(sysfs))
    open(sysfs + "/class/drm/card0-DSI-1/dpms", "w").write("Off\n")
    check("its DPMS Off reads dark", dt.screen_dark(sysfs))
    paths = dt.dsi_dpms_paths(sysfs)
    check("cached paths: DPMS Off reads dark", dt.screen_dark(paths=paths) is True)
    open(sysfs + "/class/drm/card0-DSI-1/dpms", "w").write("On\n")
    check("cached paths: DPMS On reads lit", dt.screen_dark(paths=paths) is False)
    check("cached paths: empty list reads dark", dt.screen_dark(paths=[]) is True)

check("poll_timeout: dark without proximity claim uses idle poll",
      dt.poll_timeout(True, False) == dt.DARK_IDLE_POLL)
check("poll_timeout: dark with proximity claim uses fast poll",
      dt.poll_timeout(True, True) == dt.DARK_POLL)
check("poll_timeout: lit screen uses fast poll",
      dt.poll_timeout(False, False) == dt.DARK_POLL and dt.poll_timeout(False, True) == dt.DARK_POLL)

# Picked up: wakes a dark phone, unless it is in a pocket; a lit one is left alone.
def picked_up(near, dpms):
    touch, touch_end = os.pipe()
    pickup, woken = dt.Pickup(), []
    pickup._seen()
    pickup._seen()               # two at once are one
    os.close(touch_end)          # the "touchscreen" ends, so watch() comes back
    saved = dt.wake, dt.dsi_dpms_paths, dt.lock_dark_unlocked
    with tempfile.NamedTemporaryFile("w+") as fh:
        fh.write(dpms)
        fh.flush()
        dt.wake, dt.dsi_dpms_paths, dt.lock_dark_unlocked = lambda: woken.append(1), lambda: [fh.name], lambda: None
        try:
            dt.watch(touch, FakeProximity(near=near), pickup)
        finally:
            dt.wake, dt.dsi_dpms_paths, dt.lock_dark_unlocked = saved
    return len(woken)


check("picked up while dark: wakes once", picked_up(False, "Off\n") == 1)
check("picked up in a pocket: stays dark", picked_up(True, "Off\n") == 0)
check("picked up while lit: nothing", picked_up(False, "On\n") == 0)


# While the screen is surely lit nothing is fed to the detector: no
# omamobile-keys for two quick taps on a key. Dark, they wake as before.
def tapped_twice(dpms, backlight=False):
    touch, touch_end = os.pipe()
    woken, mutes = [], []
    for t, type_, code, value in tap(10.0, 500, 1000) + tap(10.2, 500, 1000):
        os.write(touch_end, dt.EVENT.pack(int(t), int(t % 1 * 1e6), type_, code, value))
    os.close(touch_end)
    names = "wake", "dsi_dpms_paths", "lock_dark_unlocked", "backlight_off", "mute_moves"
    saved = [getattr(dt, n) for n in names]
    with tempfile.NamedTemporaryFile("w+") as fh:
        fh.write(dpms or "")
        fh.flush()
        fakes = (lambda: woken.append(1), lambda: [fh.name] if dpms else [], lambda: None,
                 lambda paths: backlight, lambda fd, on: mutes.append(on))
        for n, f in zip(names, fakes):
            setattr(dt, n, f)
        try:
            dt.watch(touch, FakeProximity())
        finally:
            for n, f in zip(names, saved):
                setattr(dt, n, f)
    return len(woken), mutes


check("double tap while lit: nothing runs, moves are muted", tapped_twice("On\n") == (0, [True]), tapped_twice("On\n"))
check("double tap while dark: wakes, nothing muted", tapped_twice("Off\n") == (1, []), tapped_twice("Off\n"))
check("DPMS On with the backlight off: still wakes", tapped_twice("On\n", True) == (1, []))
check("no DSI connector: still wakes, nothing muted", tapped_twice(None) == (1, []))
with tempfile.TemporaryDirectory() as sysfs:
    check("no backlight: not off", dt.backlight_off(dt.backlight_paths(sysfs)) is False)
    os.makedirs(sysfs + "/class/backlight/panel")
    for value, off in (("0", False), ("4", True)):
        open(sysfs + "/class/backlight/panel/bl_power", "w").write(value + "\n")
        check("bl_power %s: %s" % (value, "off" if off else "on"), dt.backlight_off(dt.backlight_paths(sysfs)) is off)
with tempfile.TemporaryDirectory() as home:
    os.environ["HOME"], config = home, home + "/.config"
    check("pick up to wake is off by default", not dt.pickup_wanted())
    os.makedirs(config + "/omamobile")
    open(config + "/omamobile/pickup-wake", "w").close()
    check("pick up to wake is on with its file", dt.pickup_wanted())

sys.exit(1 if failures else 0)

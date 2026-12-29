#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for bin/omamobile-longpress-menu: the long-press detector against
synthetic multi-touch streams, the panel-to-screen transform, and where a
press lands in a fake Hyprland (which window, which layers, which class)."""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "bin", "omamobile-longpress-menu")
failures = 0


def check(name, condition, detail=""):
    global failures
    print("%s - longpress-menu: %s%s" % ("ok" if condition else "not ok", name, "" if condition else "  # " + str(detail)))
    if not condition:
        failures += 1


loader = importlib.machinery.SourceFileLoader("longpress", TOOL)
spec = importlib.util.spec_from_loader("longpress", loader)
lp = importlib.util.module_from_spec(spec)
loader.exec_module(lp)

XR, YR = (0, 1439), (0, 3119)


def down(p, t, slot, tid, x, y):
    for e in [(lp.EV_ABS, lp.ABS_MT_SLOT, slot), (lp.EV_ABS, lp.ABS_MT_TRACKING_ID, tid),
              (lp.EV_ABS, lp.ABS_MT_POSITION_X, x), (lp.EV_ABS, lp.ABS_MT_POSITION_Y, y), (lp.EV_SYN, 0, 0)]:
        p.feed(t, *e)


def move(p, t, slot, x, y):
    for e in [(lp.EV_ABS, lp.ABS_MT_SLOT, slot), (lp.EV_ABS, lp.ABS_MT_POSITION_X, x),
              (lp.EV_ABS, lp.ABS_MT_POSITION_Y, y), (lp.EV_SYN, 0, 0)]:
        p.feed(t, *e)


def up(p, t, slot):
    for e in [(lp.EV_ABS, lp.ABS_MT_SLOT, slot), (lp.EV_ABS, lp.ABS_MT_TRACKING_ID, -1), (lp.EV_SYN, 0, 0)]:
        p.feed(t, *e)


# A still finger fires once, at HOLD, with its point normalised.
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
check("not before the hold", p.due(lp.HOLD - 0.01) is None)
pt = p.due(lp.HOLD + 0.01)
check("fires at the hold", pt is not None and abs(pt[0] - 0.5) < 0.01 and abs(pt[1] - 0.5) < 0.01, pt)
check("fires once", p.due(lp.HOLD + 1) is None)
check("the finger is still down", not p.lifted())
up(p, 2.0, 0)
check("then it lifts", p.lifted())
down(p, 3.0, 0, 2, 100, 100)
check("a new press fires again", p.due(3.0 + lp.HOLD + 0.01) is not None)

# Jitter within the slop is still a press; a drag is not.
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
move(p, 0.2, 0, 730, 1565)
check("small jitter keeps the press", p.due(lp.HOLD + 0.01) is not None)
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
move(p, 0.2, 0, 720, 1700)
check("a drag cancels it", p.due(lp.HOLD + 0.01) is None)
up(p, 1.0, 0)
down(p, 2.0, 0, 3, 720, 1560)
check("the next press after a drag fires", p.due(2.0 + lp.HOLD + 0.01) is not None)

# A second finger cancels it, until every finger is up.
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
down(p, 0.1, 1, 2, 300, 300)
check("a second finger cancels it", p.due(lp.HOLD + 0.01) is None)
up(p, 0.6, 1)
check("lifting one of two fingers does not re-arm it", p.due(2.0) is None)

# After the hold completes, the click waits for the lift, and a drag or a
# second finger in between still cancels it.
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
p.due(lp.HOLD + 0.01)
check("no release while the finger is down", not p.take_release())
up(p, 1.0, 0)
check("a clean lift releases the hold", p.take_release())
check("the release is read once", not p.take_release())
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
check("a hold that turns into a drag fires first", p.due(lp.HOLD + 0.01) is not None)
move(p, 0.8, 0, 720, 2560)
up(p, 1.0, 0)
check("but a drag after the hold drops the click", not p.take_release())
p = lp.LongPress(XR, YR)
down(p, 0.0, 0, 1, 720, 1560)
p.due(lp.HOLD + 0.01)
down(p, 0.8, 1, 2, 300, 300)
up(p, 0.9, 1)
up(p, 1.0, 0)
check("a pinch after the hold drops the click", not p.take_release())
down(p, 2.0, 0, 3, 720, 1560)
p.due(2.0 + lp.HOLD + 0.01)
up(p, 3.0, 0)
check("the next clean hold releases again", p.take_release())

# The transform: 0 is the panel, the rest rotate counter-clockwise.
check("transform 0 is the identity", lp.to_screen(0.2, 0.3, 0) == (0.2, 0.3))
check("transform 2 turns it upside down", lp.to_screen(0.2, 0.3, 2) == (0.8, 0.7))
for t in range(8):
    corners = {lp.to_screen(u, v, t) for u in (0, 1) for v in (0, 1)}
    check("transform %d maps corners to corners" % t, corners == {(0, 0), (0, 1), (1, 0), (1, 1)}, corners)
# Transform 1 as Hyprland maps a touch (and as a finger on a phone turned
# left found it): the panel's left edge is the screen's bottom.
check("transform 1 is Hyprland's touch mapping", lp.to_screen(0.811, 0.441, 1) == (1 - 0.441, 0.811), lp.to_screen(0.811, 0.441, 1))
check("transform 3 the other way", lp.to_screen(0.811, 0.441, 3) == (0.441, 1 - 0.811), lp.to_screen(0.811, 0.441, 3))
a, b = lp.to_screen(0.25, 0.1, 1), lp.to_screen(0.25, 0.1, 3)
check("90 and 270 are opposite", (round(a[0] + b[0], 6), round(a[1] + b[1], 6)) == (1, 1), (a, b))


# Where a press lands, against canned hyprctl answers.
class Done:
    def __init__(self, out="", rc=0):
        self.stdout, self.returncode = out, rc


def fake(monitors, layers, clients, calls):
    """layers: (namespace, level, keyboard, x, y, w, h) on DSI-1, as the Lua query answers."""
    def run(argv, **kw):
        calls.append(argv)
        if argv[:2] == ["hyprctl", "-j"]:
            return Done(json.dumps({"monitors": monitors, "clients": clients}[argv[2]]))
        if argv[:2] == ["hyprctl", "repl"]:
            return Done("\n".join("|".join(["DSI-1"] + [str(f) for f in l]) for l in layers) + "\n")
        return Done("ok")
    return run


mon = [{"name": "DSI-1", "focused": True, "x": 0, "y": 0, "width": 1440, "height": 3120,
        "scale": 3, "transform": 0, "activeWorkspace": {"id": 1}}]
# What the shell keeps mapped with nothing open (as read on a phone): every
# idle overlay covers most of the screen but takes no keyboard.
idle = [("omarchy-dock", 2, 0, 0, 789, 480, 207), ("omamobile-launcher", 2, 0, 0, 44, 480, 952),
        ("omarchy-bar", 2, 0, 0, 0, 480, 30), ("omarchy-notifications", 3, 0, 86, 0, 394, 1040),
        ("omamobile-back", 3, 0, 416, 44, 64, 952), ("omamobile-back", 3, 0, 0, 44, 64, 952)]
bar = idle + [("some-new-panel", 2, 0, 0, 0, 480, 30)]
brave = {"class": "brave-browser", "mapped": True, "hidden": False, "workspace": {"id": 1},
         "at": [0, 30], "size": [480, 950]}
calls = []
h = lp.Hyprland(fake(mon, bar, [brave], calls))
check("a press over Brave lands in layout coordinates", h.target(0.5, 0.5) == (240, 520), h.target(0.5, 0.5))
check("a press on an unknown panel is left to the shell", h.target(0.5, 0.01) is None)
h = lp.Hyprland(fake(mon, idle, [brave], []))
check("the idle overlays do not block a press", h.target(0.5, 0.5) == (240, 520), h.target(0.5, 0.5))
check("nor at the screen edge", h.target(0.01, 0.5) == (5, 520), h.target(0.01, 0.5))
qs = idle + [("omamobile-quicksettings", 3, 2, 0, 0, 480, 1040)]
check("an open sheet is left to the shell", lp.Hyprland(fake(mon, qs, [brave], [])).target(0.5, 0.5) is None)
drawer = [l if l[0] != "omamobile-launcher" else l[:2] + (1,) + l[3:] for l in idle]
check("an open drawer (an idle overlay taking the keyboard) is left to the shell",
      lp.Hyprland(fake(mon, drawer, [brave], [])).target(0.5, 0.5) is None)
other = [("omamobile-quicksettings", 3, 2, 0, 0, 480, 1040)]
other_mon = lambda argv, **kw: (Done("HDMI-A-1|" + "|".join(str(f) for f in other[0]) + "\n") if argv[1] == "repl"
                                else fake(mon, [], [brave], [])(argv))
check("a sheet on another monitor does not count", lp.Hyprland(other_mon).target(0.5, 0.5) == (240, 520))

check("a press below every window (the dock) does nothing", h.target(0.5, 0.99) is None)
for cls in ("chrome-web.whatsapp.com__-Default", "brave-app.hey.com__-Default", "chromium-x.com__home-Profile_1"):
    check("a web app (%s) counts" % cls, lp.CLASSES.match(cls) is not None)
for cls in ("chrome", "brave-browser-nightly-extra x", "signal", "code-oss", "foot"):
    check("%s is not a Chromium-family window" % cls, lp.CLASSES.match(cls) is None)
foot = dict(brave, **{"class": "foot"})
check("foot keeps its own long press", lp.Hyprland(fake(mon, bar, [foot], [])).target(0.5, 0.5) is None)
other_ws = dict(brave, workspace={"id": 2})
check("a window on another workspace does not count", lp.Hyprland(fake(mon, bar, [other_ws], [])).target(0.5, 0.5) is None)
rot = [dict(mon[0], transform=1)]
wide = dict(brave, at=[0, 0], size=[1040, 480])
r = lp.Hyprland(fake(rot, [], [wide], [])).target(0.5, 0.5)
check("a rotated screen swaps the layout's width and height", r == (520, 240), r)
calls = []
lp.Hyprland(fake(mon, bar, [brave], calls)).right_click(240, 520)
check("the pointer moves there, then wlrctl right-clicks",
      calls == [["hyprctl", "dispatch", "hl.dsp.cursor.move({ x = 240, y = 520 })"],
                ["wlrctl", "pointer", "click", "right"]], calls)
check("no Hyprland answers: nothing", lp.Hyprland(lambda *a, **k: Done("", 1)).target(0.5, 0.5) is None)

sys.exit(1 if failures else 0)

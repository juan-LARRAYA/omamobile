#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for the native C omamobile-doubletap (src/doubletap.c):
1. Double-tap gesture detector via --feed against synthetic event streams.
2. End-to-end daemon behaviour against a fake evdev FIFO, fake DSI sysfs,
   and stub omamobile-keys: double tap when lit, DPMS On->Off triggers
   dark-unlocked, double tap when dark triggers double-tap."""

import os
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
BTN_TOUCH = 0x14A
ABS_MT_POSITION_X, ABS_MT_POSITION_Y = 0x35, 0x36
failures = 0


def check(name, condition, detail=""):
    global failures
    print("%s - doubletap: %s%s" % ("ok" if condition else "not ok", name, "" if condition else "  # " + str(detail)))
    if not condition:
        failures += 1


def find_bin(tmp):
    bdir = os.environ.get("OMAMOBILE_SHELL_BUILDDIR")
    if bdir and os.path.isfile(os.path.join(bdir, "omamobile-doubletap")):
        return os.path.join(bdir, "omamobile-doubletap")
    out = os.path.join(tmp, "omamobile-doubletap")
    subprocess.run(["make", "-s", "-C", os.path.join(PKG, "src"), "BUILDDIR=" + tmp, out], check=True)
    return out


def tap(t, x, y, length=0.08):
    return [(t, EV_ABS, ABS_MT_POSITION_X, x), (t, EV_ABS, ABS_MT_POSITION_Y, y),
            (t, EV_KEY, BTN_TOUCH, 1), (t + length, EV_KEY, BTN_TOUCH, 0)]


def wakes(tool, *taps):
    events = [e for group in taps for e in group]
    payload = "150\n" + "".join("%.6f %d %d %d\n" % e for e in events)
    r = subprocess.run([tool, "--feed"], input=payload, capture_output=True, text=True, check=True)
    return len([l for l in r.stdout.splitlines() if l.strip()])


def daemon_test(tool, tmp):
    sysfs = os.path.join(tmp, "sys")
    dsi = os.path.join(sysfs, "class", "drm", "card0-DSI-1")
    bindir = os.path.join(tmp, "bin")
    os.makedirs(dsi)
    os.makedirs(bindir)
    dpms_path = os.path.join(dsi, "dpms")
    with open(dpms_path, "w") as f:
        f.write("On\n")
    log = os.path.join(tmp, "keys.log")
    keys = os.path.join(bindir, "omamobile-keys")
    with open(keys, "w") as f:
        f.write('#!/bin/sh\necho "keys $*" >> "%s"\n' % log)
    os.chmod(keys, 0o755)
    fifo = os.path.join(tmp, "evdev")
    os.mkfifo(fifo)
    env = dict(os.environ,
               OMAMOBILE_DOUBLETAP_DEVICE=fifo,
               OMAMOBILE_DOUBLETAP_SYSFS=sysfs,
               OMAMOBILE_DOUBLETAP_BUS="session",
               PATH=bindir + ":" + os.environ.get("PATH", ""))
    proc = subprocess.Popen([tool], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
    fd = os.open(fifo, os.O_WRONLY)
    try:
        def send_ev(ty, code, val):
            now = time.time()
            os.write(fd, struct.pack("llHHi", int(now), int((now % 1) * 1e6), ty, code, val))

        def send_tap(x, y):
            send_ev(EV_ABS, ABS_MT_POSITION_X, x)
            send_ev(EV_ABS, ABS_MT_POSITION_Y, y)
            send_ev(EV_KEY, BTN_TOUCH, 1)
            send_ev(EV_SYN, 0, 0)
            time.sleep(0.04)
            send_ev(EV_KEY, BTN_TOUCH, 0)
            send_ev(EV_SYN, 0, 0)

        time.sleep(0.4)
        with open(dpms_path, "w") as f:
            f.write("Off\n")
        time.sleep(0.5)
        send_tap(500, 1000)
        time.sleep(0.1)
        send_tap(510, 1005)
        time.sleep(0.4)
    finally:
        os.close(fd)
        proc.terminate()
        proc.wait(timeout=5)
    got = open(log).read().splitlines() if os.path.exists(log) else []
    check("DPMS On->Off triggers dark-unlocked", "keys dark-unlocked" in got, got)
    check("double tap while dark triggers double-tap", "keys double-tap" in got, got)


with tempfile.TemporaryDirectory() as tmp:
    tool = find_bin(tmp)
    check("two quick taps in one place wake", wakes(tool, tap(10.0, 500, 1000), tap(10.25, 520, 1010)) == 1)
    check("a single tap doesn't", wakes(tool, tap(10.0, 500, 1000)) == 0)
    check("taps further apart than 400 ms don't", wakes(tool, tap(10.0, 500, 1000), tap(10.6, 500, 1000)) == 0)
    check("taps far apart on the screen don't", wakes(tool, tap(10.0, 100, 1000), tap(10.2, 700, 1000)) == 0)
    check("a long press then a tap doesn't", wakes(tool, tap(10.0, 500, 1000, length=0.6), tap(10.7, 500, 1000)) == 0)
    check("a tap then a long press doesn't", wakes(tool, tap(10.0, 500, 1000), tap(10.2, 500, 1000, length=0.6)) == 0)
    check("three quick taps wake once", wakes(tool, tap(10.0, 500, 1000), tap(10.2, 500, 1000), tap(10.4, 500, 1000)) == 1)
    check("four quick taps wake twice", wakes(tool, *(tap(10.0 + 0.2 * i, 500, 1000) for i in range(4))) == 2)
    check("a swipe doesn't count as a tap", wakes(tool, tap(10.0, 500, 1000, length=0.5), tap(10.6, 500, 1000)) == 0)
    daemon_test(tool, tmp)

sys.exit(1 if failures else 0)

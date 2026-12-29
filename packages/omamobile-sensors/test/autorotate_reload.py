#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""autorotate applies the rotation again after Hyprland's configreloaded event."""
import os
import socket
import sys
import tempfile

import autorotate as a
from gi.repository import GLib

applied = []
screen = 0                                 # the transform Hyprland reports
a.monitor_transform = lambda name=None: screen
a.apply = lambda transform, name=None, dry_run=False: applied.append(transform)
loop = GLib.MainContext.default()


def spin(ms=150):
    done = []
    GLib.timeout_add(ms, lambda: done.append(1) or False)
    while not done:
        loop.iteration(True)


class Args:
    monitor = None
    dry_run = True


with tempfile.TemporaryDirectory() as runtime:
    os.environ['XDG_RUNTIME_DIR'] = runtime
    os.environ['HYPRLAND_INSTANCE_SIGNATURE'] = 'test'
    os.makedirs(os.path.join(runtime, 'hypr', 'test'))
    path = a.event_socket_path()

    def listen():
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(path)
        s.listen(1)
        s.settimeout(8)
        return s

    r = a.Rotator.__new__(a.Rotator)      # no D-Bus here
    r.args, r.current = Args, None
    server = listen()
    r._watch_hyprland()
    conn, _ = server.accept()

    conn.sendall(b'configreloaded>>\n')
    spin()
    assert applied == [], applied          # nothing turned yet
    r.current = 0
    conn.sendall(b'configreloaded>>\n')
    spin()
    assert applied == [], applied          # portrait already
    r.current = 1
    conn.sendall(b'activewindow>>foot,configreloaded>>\nworkspace>>2\n')
    spin()
    assert applied == [], applied          # other events, whatever they contain
    conn.sendall(b'workspace>>1\nconfigrel')
    spin()
    conn.sendall(b'oaded>>\n')
    spin()
    assert applied == [1], applied         # once, also when it comes in two parts

    screen = 1
    conn.sendall(b'configreloaded>>\n')
    spin()
    assert applied == [1], applied         # a reload that left the rotation alone
    screen = 0
    os.environ['OMAMOBILE_TEST_LOCKED'] = '1'
    conn.sendall(b'configreloaded>>\n')
    spin()
    assert applied == [1], applied         # the lock screen isn't turned
    del os.environ['OMAMOBILE_TEST_LOCKED']

    # Hyprland gone and back: connected again
    conn.close()
    server.close()
    os.unlink(path)
    spin()
    server = listen()
    end = GLib.get_monotonic_time() + 8_000_000
    server.setblocking(False)
    conn = None
    while conn is None and GLib.get_monotonic_time() < end:
        spin(100)
        try:
            conn, _ = server.accept()
        except BlockingIOError:
            pass
    assert conn, 'not connected again'
    conn.sendall(b'configreloaded>>\n')
    spin()
    assert applied == [1, 1], applied

    os.environ.pop('HYPRLAND_INSTANCE_SIGNATURE')
    assert a.event_socket_path() is None and r._watch_hyprland() is False
sys.exit(0)

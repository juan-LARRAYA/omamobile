# SPDX-License-Identifier: MIT
"""Whether the screen is locked, from the compositor that enforces the lock.

Raw motion can give away what is typed on the screen, the lock screen's PIN
included, so the proxy's motion streams send nothing while the phone is locked.
Hyprland has no event for its session lock, and nothing sets logind's
LockedHint, so this asks Hyprland's request socket (`j/locked`) every PERIOD
seconds, only while a stream is claimed.

Anything but a fresh, clear "unlocked" counts as locked: no compositor, an
answer that is late or makes no sense, any one of several compositors locked.
"""
import glob
import json
import os
import socket
import sys
import threading
import time

PERIOD = 0.25    # s between questions
TIMEOUT = 0.25   # s for a whole answer
FRESH = 1.0      # s an "unlocked" stays good for


def ask(path, timeout=TIMEOUT):
    """True or False as the compositor at path says, None if nothing listens there."""
    end = time.monotonic() + timeout
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        try:
            s.connect(path)
        except (ConnectionRefusedError, FileNotFoundError):
            return None     # left behind by a compositor that has gone
        s.sendall(b'j/locked')
        data = b''
        while len(data) < 4096:
            s.settimeout(max(end - time.monotonic(), 0.001))    # for the whole answer
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
    return json.loads(data)['locked'] is not False


def unlocked(runtime):
    """True only if a compositor under runtime answers, and all that do say unlocked."""
    answers = []
    for path in glob.glob(os.path.join(glob.escape(runtime), '*', 'hypr', '*', '.socket.sock')):
        try:
            answers.append(ask(path))
        except (OSError, ValueError, KeyError, TypeError):
            return False
    answers = [a for a in answers if a is not None]
    return bool(answers) and not any(answers)


class LockWatch:
    """Asks in a thread of its own, so a stuck compositor can't stall the sensors.
    on_change runs in that thread, after `open` may have changed."""

    def __init__(self, runtime, on_change, clock=time.monotonic):
        self.runtime = runtime
        self.on_change = on_change
        self.clock = clock
        self.good_until = 0.0
        self.stop_event = None

    @property
    def open(self):
        """The phone is unlocked, by an answer that is still fresh."""
        return self.clock() < self.good_until

    def check(self):
        asked = self.clock()
        self.good_until = asked + FRESH if unlocked(self.runtime) else 0.0
        return self.open

    def start(self):
        """Ask once now, then keep asking until stop()."""
        if self.stop_event is not None:
            return
        self.stop_event = threading.Event()
        last = self.check()
        threading.Thread(target=self._run, args=(self.stop_event, last), daemon=True).start()

    def stop(self):
        if self.stop_event is not None:
            self.stop_event.set()
            self.stop_event = None
        self.good_until = 0.0

    def _run(self, stop, last):
        while not stop.wait(PERIOD):
            try:
                now = self.check()
            except Exception as e:  # noqa: BLE001 - keep asking; until then it counts as locked
                self.good_until, now = 0.0, False
                print(f'lock check: {e}', file=sys.stderr, flush=True)
            if now != last:
                last = now
                self.on_change()

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Try stopping black frames on Komodo for a bounded interval."""
import argparse
import fcntl
import os
from pathlib import Path
import signal
import sys

COMPATIBLE = Path("/sys/firmware/devicetree/base/compatible")
SCREEN_OFF = Path("/sys/module/gs_decon/parameters/screen_off")


def mode(fd):
    value = os.pread(fd, 32, 0).strip()
    if value not in (b"0", b"1", b"2"):
        raise ValueError("unrecognized gs_decon screen_off mode")
    return int(value)


def set_mode(fd, value):
    data = f"{value}\n".encode()
    if os.pwrite(fd, data, 0) != len(data) or mode(fd) != value:
        raise OSError(f"could not confirm screen_off={value}")


def trial(compatible, parameter, seconds, wait):
    if b"google,zumapro-komodo" not in compatible.read_bytes().split(b"\0"):
        raise ValueError("expected a Pixel 9 Pro XL (komodo)")
    flags = os.O_RDONLY if seconds is None else os.O_RDWR
    fd = os.open(parameter, flags | os.O_NOFOLLOW)
    try:
        if seconds is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = mode(fd)
        if seconds is None or current != 0:
            print(f"screen_off={current} (unchanged)")
            return
        try:
            set_mode(fd, 1)
            print(f"screen_off=1 for up to {seconds}s. Blank the screen normally.", flush=True)
            wait(seconds)
        finally:
            # A different policy takes precedence. Keep the original open
            # file across the wait so a reloaded module is never targeted.
            if mode(fd) == 1:
                set_mode(fd, 0)
                print("Restored screen_off=0")
            else:
                print("screen_off changed during the trial. Leaving it alone.")
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, help="trial length, 1 to 600 (default: read only)")
    seconds = parser.parse_args().seconds
    if seconds is not None and not 1 <= seconds <= 600:
        parser.error("--seconds must be between 1 and 600")
    # Block signals before writing. A signal even just before the timed
    # wait then ends it immediately, without interrupting restoration.
    signals = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, signals)
    try:
        trial(COMPATIBLE, SCREEN_OFF, seconds, lambda n: signal.sigtimedwait(signals, n))
    except (OSError, ValueError) as error:
        sys.exit(f"blank-idle: {error}")
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


if __name__ == "__main__":
    main()

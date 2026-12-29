#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Observe an attended Grizzly B return on macOS. Never send or select a slot."""

import argparse
import json
from pathlib import Path
import plistlib
import re
import runpy
import subprocess
import sys
import time

USB = runpy.run_path(str(Path(__file__).with_name("check-stock-usb2.py")))
SLOT = runpy.run_path(str(Path(__file__).with_name("check-slot-b.py")))
FIELDS = ("current-slot", "enter-reason", "slot-retry-count:a", "slot-retry-count:b",
          "slot-successful:b", "slot-unbootable:b")
ERRORS = (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException)


def snapshot(serial):
    # One bounded read. Do not retain the raw reply, even on failure.
    result = subprocess.run(["fastboot", "-s", serial, "getvar", "all"],
                            capture_output=True, timeout=4, check=True, text=True)
    values = {}
    for line in (result.stdout + "\n" + result.stderr).splitlines():
        line = line.strip().removeprefix("(bootloader)").strip()
        for key in (*FIELDS, "serialno", "product", "is-userspace"):
            if line.startswith(key + ":"):
                value = line[len(key) + 1:].strip()
                if values.setdefault(key, value) != value:
                    raise ValueError("conflicting Fastboot fields")
    if (values.get("serialno") != serial or values.get("product") != "grizzly"
            or values.get("is-userspace") != "no"):
        raise ValueError("unexpected Fastboot identity")
    # Do not copy free-form bootloader text into the timeline.
    if values.get("enter-reason") == "DBL request":
        values["enter-reason"] = "dbl request"
    elif values.get("enter-reason") not in {"vol down pressed", "reboot bootloader"}:
        values["enter-reason"] = "unknown"
    for key, allowed in zip(FIELDS, ("[ab]", "[a-z ]+", "[0-3]", "[0-3]",
                                     "yes|no", "yes|no"), strict=True):
        if not re.fullmatch(allowed, values.get(key, "")):
            raise ValueError("invalid or absent " + key)
    return {key: values[key] for key in FIELDS}


def visible(serial):
    devices = subprocess.run(["fastboot", "devices"], capture_output=True,
                             text=True, check=True, timeout=2).stdout
    return any(line.split()[:2] == [serial, "fastboot"] for line in devices.splitlines())


def sample():
    data = subprocess.run(["/usr/sbin/ioreg", "-a", "-l", "-w", "0", "-p",
                           "IOService", "-r", "-c", "IOUSBHostDevice"],
                          capture_output=True, check=True, timeout=2).stdout
    registry = plistlib.loads(data)
    if not isinstance(registry, list) or not registry:
        raise ValueError("missing USB registry")
    state = USB["fixture_snapshot"](registry, USB["matching_ports"](registry))
    return len(state["fixtures"]), state["verified_callouts"], len(state["candidates"])


def classify(before, after):
    if (after["current-slot"] != "b" or after["slot-successful:b"] != "no"
            or after["slot-unbootable:b"] != "no"):
        return "unexpected_slot_state"
    spent = int(before["slot-retry-count:b"]) - int(after["slot-retry-count:b"])
    if spent > 1:
        return "extra_b_try"
    return "one_b_try" if spent == 1 else "unexpected_counter"


def observe(serial, stream):
    start = time.monotonic()

    def emit(event, **fields):
        now = time.monotonic()
        row = dict(event=event, monotonic_s=round(now, 3), elapsed_s=round(now-start, 3),
                   **fields)
        print(json.dumps(row), file=stream, flush=True)
        if event != "sample":
            print(event, flush=True)

    before = snapshot(serial)
    if (before["current-slot"] != "b" or before["slot-retry-count:b"] != "3"
            or before["slot-successful:b"] != "no" or before["slot-unbootable:b"] != "no"
            or not visible(serial) or sample() != (0, 0, 0)):
        raise ValueError("need freshly selected B and no existing USB fixture")
    emit("armed", **before)
    departed = None
    missing = 0
    attached = False
    seen = False
    suspect = False
    gap = False
    deadline = start + 60
    while time.monotonic() < deadline:
        try:
            fastboot = visible(serial)
            if departed is not None and fastboot:
                emit("fastboot_seen")
                try:
                    after = snapshot(serial)
                except ERRORS:
                    emit("capture_failed")
                    return 1
                if after["current-slot"] == "b" and after["slot-retry-count:b"] == "1":
                    print("One B try left. Select and verify stock A immediately.",
                          file=sys.stderr, flush=True)
                result = classify(before, after)
                emit(result, **after)
                incomplete = (suspect or gap or not seen
                              or after["enter-reason"] in {"unknown", "dbl request"})
                if incomplete:
                    emit("inconclusive")
                return int(incomplete or result != "one_b_try")
            count, ports, candidates = sample()
        except ERRORS:
            emit("sample_gap")
            gap = True
            missing = 0
        else:
            emit("sample", fastboot=fastboot, fixtures=count, callouts=ports,
                 candidates=candidates)
            if departed is None:
                missing = 0 if fastboot else missing + 1
                if missing >= 2 or (count and not fastboot):
                    departed = time.monotonic()
                    deadline = departed + 300
                    emit("fastboot_departed")
            if count > 1 or ports > 1 or candidates or (count and fastboot):
                if not suspect:
                    emit("ambiguous_usb")
                suspect = True
            if count and not attached:
                if seen:
                    emit("possible_b_reentry")
                    suspect = True
                else:
                    emit("fixture_seen")
                attached = seen = True
            elif not count and not candidates and attached:
                emit("fixture_detached")
                attached = False
            if (departed is not None and count and not suspect
                    and time.monotonic() - departed >= 120):
                emit("late_fixture_visible")
                suspect = True
        time.sleep(0.5)
    emit("return_timeout" if departed is not None else "departure_timeout")
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged", type=Path, help="private checked pre-selection Fastboot dump")
    parser.add_argument("timeline", type=Path, help="new private JSONL file")
    args = parser.parse_args()
    try:
        staged = SLOT["fastboot_vars"](args.staged)
        serial = staged.get("serialno", "")
        if (not re.fullmatch("[A-Za-z0-9_-]+", serial) or staged.get("product") != "grizzly"
                or staged.get("current-slot") != "a" or staged.get("slot-retry-count:b") != "3"):
            raise ValueError("invalid baseline")
        with USB["open_observation"](args.timeline) as stream:
            return observe(serial, stream)
    except ERRORS as error:
        parser.exit(1, f"Observation incomplete ({type(error).__name__}). Prioritize recovery.\n")


if __name__ == "__main__":
    sys.exit(main())

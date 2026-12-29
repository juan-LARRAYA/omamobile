#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the two idle AK7375 consumers on Komodo without waking either lens."""
from pathlib import Path
import re
import sys


def idle_lenses(driver):
    devices = sorted(p for p in driver.iterdir() if re.fullmatch(r"[0-9]+-[0-9a-f]{4}", p.name))
    if len(devices) != 2:
        raise ValueError("expected two bound AK7375 lenses")
    for dev in devices:
        power = dev / "power"
        state = tuple((power / name).read_text().strip() for name in
                      ("control", "runtime_status", "runtime_usage", "runtime_enabled"))
        if state != ("auto", "suspended", "0", "enabled"):
            raise ValueError(f"{dev.name} is not idle under runtime PM")
    return [p.name for p in devices]


def check(root):
    driver = root / "bus/i2c/drivers/ak7375"
    devices = idle_lenses(driver)
    summary = (root / "kernel/debug/regulator/regulator_summary").read_text()
    if idle_lenses(driver) != devices:
        raise ValueError("bound lenses changed during measurement")

    # A shared rail can have other consumers. Inspect only the individual
    # enable counts, and reject a missing or ambiguous debugfs entry.
    rows = [line.split() for line in summary.splitlines()]
    powered = False
    for dev in devices:
        for supply in ("vdd", "vio"):
            key = f"{dev}-{supply}"
            matches = [row for row in rows if row and row[0] == key]
            if len(matches) != 1 or len(matches[0]) < 2 or not matches[0][1].isdecimal():
                raise ValueError(f"cannot identify a unique enable count for {key}")
            count = int(matches[0][1])
            print(f"{key} enable_count={count}")
            powered |= count > 0
    return powered


if __name__ == "__main__":
    try:
        if check(Path("/sys")):
            sys.exit("Idle lens supply still enabled")
    except (OSError, ValueError) as error:
        print(f"Inconclusive: {error}", file=sys.stderr)
        sys.exit(2)

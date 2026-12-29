#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read USB state and estimate net battery power on a wired Komodo trial."""

import argparse
import json
import time
from pathlib import Path

BOARD = Path("/sys/firmware/devicetree/base/compatible")
SUPPLIES = Path("/sys/class/power_supply")
UDC = Path("/sys/class/udc")
STATUS = {"Charging", "Discharging", "Full", "Not charging"}
STATES = {
    "not attached", "attached", "powered", "reconnecting", "unauthenticated",
    "default", "addressed", "configured", "suspended",
}
INTERVAL = 5
COUNT = 13


def read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None


def number(path):
    raw = read(path)
    if raw and raw.removeprefix("-").isdigit():
        return int(raw)
    return None


def port():
    sources = list(SUPPLIES.glob("tcpm-source-psy-*"))
    if not sources:
        return "no-tcpm", None, None
    if len(sources) != 1:
        return "ambiguous", None, None

    source = sources[0]
    online = number(source / "online")
    if online == 0:
        return "offline", None, None
    voltage = number(source / "voltage_now")
    # tcpm_psy_get_current_now() reports current_limit, in microamps.
    limit = number(source / "current_now")
    # Default Rp can leave current_limit at zero without a TCPC callback.
    if online == 1 and voltage == 5000000 and limit == 0:
        return "5V-limit-unreported", voltage, None
    if not voltage or voltage < 0 or not limit or limit < 0:
        return "unknown", None, None
    if online == 1:
        # This includes ordinary Type-C without explicit PD negotiation.
        mode = {5000000: "5V-typec-or-pd", 9000000: "9V-fixed-reported"}
        return mode.get(voltage, "other-fixed"), voltage, limit
    if online in (2, 3):
        return ("pps" if online == 2 else "spr-avs"), voltage, limit
    return "unknown", None, None


def state():
    battery = SUPPLIES / "max77779-battery"
    charger = SUPPLIES / "max77779-charger"
    status = read(battery / "status")
    online = number(charger / "online")
    gadget = [read(path) for path in UDC.glob("*/state")]
    mode, uv, ua = port()
    return {
        "mode": mode,
        "tcpm_uv": uv,
        "tcpm_limit_ua": ua,
        "status": status if status in STATUS else None,
        "online": online if online in (0, 1) else None,
        "input_limit_ua": number(charger / "input_current_limit"),
        "charge_setting_ua": number(charger / "constant_charge_current"),
        "udc": gadget[0] if len(gadget) == 1 and gadget[0] in STATES else None,
    }


def sample():
    if b"google,zumapro-komodo" not in BOARD.read_bytes().split(b"\0"):
        raise ValueError("Komodo required")
    before = state()
    battery = SUPPLIES / "max77779-battery"
    reading = {
        key: number(battery / key)
        for key in ("capacity", "temp", "current_avg", "voltage_now")
    }
    if state() != before:
        return {"mode": "changed"}
    return {**before, **reading}


def analyze(points):
    if len(points) < 2:
        raise ValueError("Need at least two samples")
    frames = [frame for _, frame in points]
    seconds = points[-1][0] - points[0][0]
    result = {
        "samples": len(points),
        "seconds": round(seconds, 1),
        "first": frames[0],
        "last": frames[-1],
        "mean_battery_w": None,
    }
    if any(not 0 < b - a <= 8 for (a, _), (b, _) in zip(points, points[1:])):
        return dict(result, quality="time-gap")

    if any(f["mode"] in {"changed", "unknown", "ambiguous", "offline"} for f in frames):
        return dict(result, quality="unstable")
    steady = (
        "mode", "online", "tcpm_uv", "tcpm_limit_ua", "status",
        "input_limit_ua", "charge_setting_ua", "udc",
    )
    if any(f[key] != frames[0][key] for key in steady for f in frames):
        return dict(result, quality="unstable")
    if frames[0]["online"] != 1 or frames[0]["status"] != "Charging":
        return dict(result, quality="not-charging")
    for f in frames:
        if any(f[key] is None for key in ("voltage_now", "current_avg", "temp", "capacity")):
            return dict(result, quality="missing-data")
        if f["voltage_now"] <= 0 or not 0 <= f["capacity"] <= 100:
            return dict(result, quality="missing-data")

    # Preserve the gauge's sign. A plugged-in phone can still drain its battery.
    watts = [(t, f["current_avg"] * f["voltage_now"] / 1e12) for t, f in points]
    joules = sum((b - a) * (u + v) / 2 for (a, u), (b, v) in zip(watts, watts[1:]))
    return dict(
        result,
        quality="battery-only",
        mean_battery_w=round(joules / seconds, 3),
        peak_temp_c=max(f["temp"] for f in frames) / 10,
    )


def measure():
    points = []
    for i in range(COUNT):
        if i:
            time.sleep(INTERVAL)
        points.append((time.clock_gettime(time.CLOCK_BOOTTIME), sample()))
    return analyze(points)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", action="store_true", help="sample for one minute")
    args = parser.parse_args()
    try:
        print(json.dumps(measure() if args.measure else sample(), sort_keys=True))
    except (ValueError, OSError) as exc:
        raise SystemExit("Cannot read Komodo power state") from exc


if __name__ == "__main__":
    main()

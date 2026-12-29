#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Report observations from one tagged v99 through v101 ramoops console, direct or relayed.

Pass --require-tag PATH pointing to the independent private build tag file.
Replay the production retention checks, including CRC on re-entry. Direct
console records have no stored CRC. Neither format authenticates the device.
"""
import argparse
import base64
import json
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
decode = runpy.run_path(str(HERE / "decode-stock-composer-te.py"))["decode"]


# Exact producer vocabulary, including the two pending-read sites.
SITES = frozenset("""on on_end flush flush_ret tail tail_ret tail_put panel outer wait done put
put_end inner base compare finish drop enable clear reset check other read
dispatch be rise fall select_r select_f call_r ret_r call_f ret_f call_v ret_v
update wake add irq-Q other-Q""".split())


def verified(data, tag, *, be_only=False):
    if not re.fullmatch("[0-9a-f]{32}", tag) or tag == "0" * 32:
        raise ValueError("invalid expected trial tag")
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "retain"
        subprocess.run(["cc", "-DRETAIN_REPLAY", "-DFRAME_CAPTURE",
                        f'-DRETAIN_TRIAL="{tag}"', HERE / "stock-composer-retain.c",
                        "-o", binary], check=True)
        replay = subprocess.run([binary], input=data, capture_output=True, timeout=15)
    if replay.returncode != 2:
        raise ValueError("trial identity, retention or frame integrity failed")
    rows = [line.split(" ", 3)[3] for line in replay.stdout.decode().splitlines()[1:-1]]
    prefix = "grizzly-composer-exec: "
    frame = [line.removeprefix(prefix) for line in rows if line.startswith(prefix + "frame ")]
    if (len(frame) != 8 or " blobs=1 fences=1" not in frame[1] or
            (not be_only and ("joined=1" not in frame[-1].split() or
                              "cut=0" not in frame[4].split())) or
            "timeline=CRTC:" not in frame[2] or prefix + "Binder profile intact" not in rows or
            sum(line.endswith(" complete=1") for line in rows) != 2):
        raise ValueError("incomplete profile or frame join")
    raw = re.findall(rb"(?m)^\[ *[0-9.]+\]\[ *T[0-9]+\] grizzly-composer-exec: (.*)$", data)
    if [line.decode() for line in raw if line.startswith(b"frame ")] not in ([], frame):
        raise ValueError("unexpected frame evidence")
    details = []
    for line in raw:
        if line.startswith(b"TE "):
            match = re.fullmatch(rb"TE (\d+\.\d{6}) cpu=(\d+) tid=\d+ (\w+|(?:other|irq)-Q) [0-9a-f]+ [0-9a-f]+", line)
            if not match or match[3].decode() not in SITES or len(details) >= 32:
                raise ValueError("invalid TE detail")
            details.append(tuple(x.decode() for x in match.groups()))
    field = frame[0].partition(" te=")[2]
    row = decode(field) if field else {"unavailable": "missing"}
    if be_only:
        return observation(frame, row), details
    return row, details


def unpack_irq(line):
    """Return original v100 fence fields and optional v101 checkpoints."""
    old = re.search(r" b=([0-9a-f]{18})$", line)
    if old:
        return old[1], None
    match = re.search(r" p=([A-Za-z0-9_-]{20})$", line)
    if not match:
        raise ValueError("missing BE evidence")
    raw = base64.urlsafe_b64decode(match[1]).hex()
    routes = ("frame-start", "rising", "falling", "other")
    stages = ("entry", "helper", "read", "ack", "dispatch")
    phases = ("panel_to_clear", "clear_to_base", "wait", "after_until_enable")
    progress = {}
    for i, phase in enumerate(phases):
        value = int(raw[18+3*i:21+3*i], 16)
        stage = value >> 7
        if stage in (30, 31) and not value & 127:
            progress[phase] = {"unavailable": "missing" if stage == 30 else "invalid"}
            continue
        if stage > 21 or (stage == 21 and not value & 32) or (value & 16 and not value & 15):
            raise ValueError("invalid BE checkpoint")
        active = None
        if stage == 21:
            active = {"unavailable": "multiple"}
        elif stage:
            leaf, step = divmod(stage - 1, 5)
            active = dict(route=routes[leaf], stage=stages[step])
        progress[phase] = dict(entries=[r for j, r in enumerate(routes) if value & (1 << j)],
                               open=active, repeated=bool(value & 16),
                               overlap=bool(value & 32), tied=bool(value & 64))
    invalid = [item.get("unavailable") == "invalid" for item in progress.values()]
    if any(invalid) and not all(invalid):
        raise ValueError("partial invalid BE record")
    return raw[:18], progress


def observation(frame, row):
    """Report handler overlap only. Never feed an unjoined sample to classify."""
    token, progress = unpack_irq(frame[3])
    selected = int(frame[3].split()[2].split("=")[1])
    names = ("absent", "outside", "frame-start", "rising", "falling", "other")
    def leaf(token):
        irq, flags = int(token[:4], 16), int(token[4], 16)
        kind = flags & 7
        if (kind >= len(names) or bool(irq) != (kind >= 2) or
                (irq == selected) != (kind == 2) or (flags & 8 and not irq)):
            raise ValueError("inconsistent BE route")
        return {"irq": irq, "route": names[kind]}, bool(flags & 8)

    edge, dispatch = leaf(token[:5])
    signal, same = leaf(token[5:10])
    us = int(token[10:], 16)
    init = int(frame[2].split(" init=")[1].replace(".", ""))
    qualified = int(frame[3].split(" signal=")[1].split()[0].replace(".", ""))
    first = row.get("first_te_read_us", 0)
    if (bool(us) != (signal["route"] != "absent") or (us and not init <= us < 120000000)
            or (qualified and (qualified != us or signal["irq"] != selected))
            or bool(first) != (edge["route"] != "absent") or (same and edge != signal)
            or (edge["irq"] and edge["irq"] == signal["irq"] and edge != signal)
            or (edge["route"] in names[2:5] and edge["route"] == signal["route"] and edge != signal)):
        raise ValueError("inconsistent BE observation")
    return dict(progress=progress, first_te_read_us=first, edge=edge, dispatch_after_ack=dispatch,
                signal_us=us, signal=signal, same_invocation=same,
                te_result=row.get("result"), te_status=row.get("unavailable", "recorded"), te_flags=row.get("flags"))


def classify(row, details):
    if "unavailable" in row:
        return "unavailable"
    cpus = {}
    for time, cpu, _ in details:
        if cpus.setdefault(time, cpu) != cpu:
            return "ambiguous"
    if row["flags"] & 0x78:
        return "ambiguous"
    if row["result"].endswith("get-error"):
        return row["result"]
    # A failed reference has no wait sample to lose to detail clipping.
    if row["flags"] & 0x80:
        return "ambiguous"
    if row["result"] in ("immediate-change", "queued-change"):
        return "count-changed"
    if not row["reads"]:
        return "unobserved"
    # No pre-clear bit value, caller identity or one-to-one event linkage.
    # Preserve all counters in JSON without guessing a cause from totals.
    if not row["irq_reads"]:
        return "outside-sample-only"
    return "timeout-with-irq-sample"


def self_test():
    producer = (HERE / "stock-composer-te.h").read_text()
    # PH rows have their own bounded channel, never TE decision inputs.
    producer = producer.split("    X(pm_begin,", 1)[0]
    assert SITES == set(re.findall(r"^    X\((\w+),", producer, re.M)) | {"irq-Q", "other-Q"}
    assert "flags" in runpy.run_path(str(HERE / "decode-stock-composer-te.py"))["FIELDS"]
    row = dict(result="queued-change", flags=0, reads=1, irq_reads=0)
    assert classify(row, []) == "count-changed"
    for flag in (8, 16, 32, 64, 128):
        assert classify(dict(row, flags=flag), []) == "ambiguous"
    for result in ("panel-get-error", "core-get-error"):
        failed = dict(row, result=result, flags=128)
        assert classify(failed, []) == result
        for warning in (8, 16, 32, 64):
            assert classify(dict(failed, flags=128 | warning), []) == "ambiguous"
        assert classify(failed, [("1", "0", "read"), ("1", "1", "clear")]) == "ambiguous"
    assert classify(row, [("1", "0", "read"), ("1", "1", "clear")]) == "ambiguous"
    assert classify(dict(row, result="timeout"), [("1", "0", "clear")]) == "outside-sample-only"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--require-tag", type=Path)
    parser.add_argument("--be-only", action="store_true",
                        help="report v100 and v101 observations without deciding frame completion")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("console", type=Path, nargs="?")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        sys.exit(0)
    if not args.require_tag:
        parser.error("--require-tag PATH is required")
    try:
        data = args.console.read_bytes() if args.console else sys.stdin.buffer.read()
        row, details = verified(data, args.require_tag.read_text().strip(), be_only=args.be_only)
        if args.be_only:
            print(json.dumps(dict(verdict="diagnostic-only", row=row)))
            sys.exit(0)
        verdict = classify(row, details)
        print(json.dumps(dict(verdict=verdict, row=row, sites=[d[2] for d in details]))
              if args.json else verdict)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"unusable: {error}")

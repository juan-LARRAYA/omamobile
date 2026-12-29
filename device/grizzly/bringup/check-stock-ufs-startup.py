#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Decode one combined startup report from a private console or single DropBox entry."""
import argparse
from pathlib import Path
import re
import runpy


idle_history = runpy.run_path(str(Path(__file__).with_name("check-stock-ufs-idle.py")))["idle_history"]


def check_accounting(rows, lanes):
    """Check that the time partitions cover every lane, including expiry."""
    phases = [[] for _ in range(lanes)]
    splits = 0
    for row in rows:
        if not row.startswith(b"phase "):
            continue
        fields = dict(item.split(b"=", 1) for item in row.split()[1:])
        if len(fields) != len(row.split()) - 1:
            raise ValueError("duplicate phase field")

        def number(key):
            value = fields.get(key, b"")
            if not value.isdigit():
                raise ValueError("missing or invalid phase counter")
            return int(value)

        lane = number(b"lane")
        if not 1 <= lane <= lanes:
            raise ValueError("invalid lane")
        part = fields.get(b"part")
        phases[lane - 1].append(part)
        totals = [number(k) for k in (b"requested_us", b"outside_us", b"unknown_us")]
        if sum(totals) != number(b"duration_us"):
            raise ValueError("CPU 0 phase duration mismatch")
        if b"expiry_us" in fields or b"before_us" in fields:
            before = fields.get(b"before_us", b"").split(b",")
            if (part != b"post_parent" or len(before) != 3 or
                    any(not v.isdigit() or int(v) > limit for v, limit in zip(before, totals)) or
                    sum(map(int, before)) != number(b"expiry_us")):
                raise ValueError("invalid post-parent expiry split")
            splits += 1
        if part == b"expired_wait":
            splits += 1
    for parts in phases:
        if parts not in ([b"pre_parent", b"post_parent"],
                         [b"pre_parent", b"expired_wait", b"post_parent"]):
            raise ValueError("missing or out-of-order phase")
    if splits != sum(b" uic_expired " in row for row in rows):
        raise ValueError("expiry count mismatch")


def check_history(rows, lanes):
    states = []
    initial = []
    for row in rows:
        if b" uic_sent " in row:
            stamp = re.match(rb"(\d+)\.(\d{6}) cpu=", row)
            if not stamp:
                raise ValueError("invalid send timestamp")
            state, _, _ = idle_history(row, int(stamp[1])*1000000 + int(stamp[2]))
            if re.search(rb" arg1=0x15[68]00000 ", row):
                states.append({-2: b"unknown", -1: b"awake"}.get(state, str(state).encode()))
        if row.startswith(b"phase ") and b" part=pre_parent " in row:
            initial.append(dict(item.split(b"=", 1) for item in row.split()[1:]).get(b"idle_start"))
    if len(states) != lanes or states != initial:
        raise ValueError("lane send and initial state disagree")


def check_ipi(row, lane, offsets, total, strict):
    """Check dispatch-relative time and tie order against retained waiter edges."""
    match = re.fullmatch(
        rb"ipi lane=(\d+) mask=(\d+) invalid=(\d+) count=(\d+) omitted=(\d+)"
        rb"((?: (?:(?:send|above|below):\d+|(?:entry|exit):[012])@\d+/\d+)*)", row)
    if not match:
        raise ValueError("unexpected IPI summary")
    number, mask, invalid, count, omitted = map(int, match.groups()[:5])
    edges = match[6].split()
    if (number != lane or mask > 15 or len(edges) != min(count, 12) or
            omitted != count - len(edges)):
        raise ValueError("invalid IPI accounting")
    if strict and (mask != 15 or invalid or omitted or total > 12):
        raise ValueError("incomplete IPI or waiter coverage")
    enabled = {b"send": 1, b"entry": 2, b"exit": 4, b"above": 8, b"below": 8}
    last = prior = 0
    for edge in edges:
        kind, _, stamp = edge.partition(b"@")
        us, before = map(int, stamp.split(b"/"))
        if (not mask & enabled[kind.split(b":")[0]] or
                us < last or not prior <= before <= total):
            raise ValueError("invalid IPI source or sequence")
        for index, offset in enumerate(offsets):
            if index >= 4:
                index += total - len(offsets)
            if (index < before and offset > us) or (index >= before and offset < us):
                raise ValueError("IPI and waiter order disagree")
        last, prior = us, before
    return last


def check_rpm(row, lane, cpu, duration, anchors, strict, idle=None):
    """Keep earlier requests signed. Only split a complete, unambiguous state 1 cycle."""
    match = re.fullmatch(
        rb"rpm lane=(\d+) cpu=([06]) mask=([0-7]) invalid=(\d+) pre=(\d+) count=(\d+) omitted=(\d+)"
        rb"((?: (?:idle:\d+|exit:0|(?:ipi|send):\d+|(?:put|get|putret|getret):-?\d+)@-?\d+)*)", row)
    if not match:
        raise ValueError("unexpected runtime PM row")
    number, core, mask, invalid, pre, total, skipped = map(int, match.groups()[:7])
    items = match[8].split()
    if (number != lane or core != cpu or pre > total or len(items) != min(total, 12)
            or skipped != total - len(items)):
        raise ValueError("invalid runtime PM accounting")
    if strict and (mask != 7 or invalid or skipped):
        raise ValueError("incomplete runtime PM coverage")
    required = {b"put": 1, b"get": 2, b"putret": 4, b"getret": 4}
    marker = b"ipi" if cpu else b"send"
    prior = None
    observed = []
    cycle = []
    anchored = False
    expected = [b"idle:1", b"put:0", b"putret:0", b"get:1", b"getret:0"]
    transitions = []
    for i, item in enumerate(items):
        key, stamp = item.split(b"@")
        kind, value = key.split(b":")
        us = int(stamp)
        before = (i if i < 4 else i + skipped) < pre
        if ((prior is not None and us < prior) or us > duration or
                (before and us > 0) or (not before and us < 0) or
                (kind in required and not mask & required[kind]) or
                (kind in (b"send", b"ipi") and kind != marker) or
                (i == 0 and before and kind != b"idle")):
            raise ValueError("invalid runtime PM edge")
        prior = us
        if kind == marker:
            if not before:
                observed.append((int(value), us))
                anchored = bool(cycle)
                if strict and not cpu and idle is not None:
                    state, age, _ = idle
                    if state >= 0 and (not cycle or transitions[-1] != (state, us - age)):
                        raise ValueError("CPU 0 idle history differs at UIC send")
                    if state < 0 and cycle:
                        raise ValueError("unexpected CPU 0 request at UIC send")
            continue
        if not strict:
            continue
        if kind == b"idle":
            if not before or not cpu:
                transitions.append((int(value), us))
            if cycle:
                raise ValueError("overlapping CPU idle requests")
            cycle = [key]
        elif kind == b"exit":
            transitions.append((4294967295, us))
            if cycle and cycle[0] == b"idle:1":
                if cycle != expected:
                    raise ValueError("unmatched or unsuccessful runtime PM pair")
            elif len(cycle) > 1:
                raise ValueError("runtime PM outside state 1")
            cycle = []
            anchored = False
        else:
            if not cycle:
                raise ValueError("runtime PM without idle request")
            cycle.append(key)
    if strict and cpu and idle is not None and transitions != idle:
        raise ValueError("CPU 6 idle transitions differ from waiter")
    # CPU 0 may re-enter idle after servicing the IRQ while the sender
    # finishes. A trailing prefix without a send is not a latency sample.
    if strict and len(cycle) > 1 and cycle != expected[:len(cycle)]:
        raise ValueError("ambiguous trailing runtime PM edges")
    if strict and (anchored or observed != anchors):
        raise ValueError("open idle request or mismatched runtime PM marker")
    return mask


def check_first(row, context, anchors, duration, strict, history, waiter, before, first_exit):
    """Validate the pinned request separately from the lossy context ring."""
    match = re.fullmatch(
        rb"first lane=(\d+) cpu=([06]) markers=(\d+) start=(\d+) count=(\d+) open=([01])"
        rb"((?: (?:idle:\d+|exit:0|(?:ipi|send):\d+|(?:put|get|putret|getret):-?\d+)@-?\d+)*)", row)
    if not match:
        raise ValueError("unexpected first request row")
    lane, cpu, markers, start, size, pending = map(int, match.groups()[:6])
    items = match[7].split()
    # check_rpm already checked the context header and its ring accounting.
    header = context.split()
    number, core, mask, invalid, pre, total, skipped = (int(field.split(b"=")[1]) for field in header[1:8])
    if ((lane, cpu) != (number, core) or start + size > total or markers > total or
            len(items) != (size if size <= 8 else 0) or
            (not markers and (start or size or pending)) or (markers and not size)):
        raise ValueError("invalid first request accounting")
    for i, item in enumerate(header[8:]):
        index = i + (skipped if i >= 4 else 0) - start
        if 0 <= index < len(items) and items[index] != item:
            raise ValueError("first request differs from runtime PM context")
    if not strict:
        return
    if mask != 7 or invalid or pending or size > 8 or markers != len(anchors) or markers > 1:
        raise ValueError("incomplete or ambiguous first request")
    if not markers:
        return  # No CPU 6 send, hence no wake sample.
    stamp = anchors[0][1]
    expected = [b"ipi" if cpu else b"send"]
    if cpu:
        prior = [edge for edge in waiter[:before] if edge.startswith(b"idle:")]
        following = [edge for edge in waiter[before:] if edge.startswith(b"idle:")]
        if prior and not prior[-1].startswith(b"idle:4294967295@"):
            if not following or not following[0].startswith(b"idle:4294967295@"):
                raise ValueError("missing waiter exit")
            expected = [prior[-1], *expected, following[0].replace(b"idle:4294967295", b"exit:0")]
        elif following and following[0].startswith(b"idle:4294967295@"):
            raise ValueError("unknown CPU 6 idle entry")
    else:
        if history is None or history[0] == -2:
            raise ValueError("unknown CPU 0 idle entry")
        state, age, _ = history
        if state >= 0:
            expected = [b"idle:%d@%d" % (state, stamp - age), *expected, b"exit:0"]
    actual = [item.split(b":")[0] if item.startswith((b"send:", b"ipi:")) else item
              for item in items if item.startswith((b"idle:", b"exit:", b"send:", b"ipi:"))]
    if not cpu and len(expected) == 3 and items:
        if not items[-1].startswith(b"exit:0@") or (first_exit is not None and
                                                   int(items[-1].split(b"@")[1]) != first_exit):
            raise ValueError("first CPU 0 exit mismatch")
        expected[-1] = items[-1]
    if actual != expected:
        raise ValueError("first request differs from idle transitions")
    # Apply the same signed timestamp, marker and state 1 pair checks
    # to this contiguous span only. The rolling context may have gaps.
    prefix = min(size, max(0, pre - start))
    span = b" ".join(header[:5] + [b"pre=%d" % prefix, b"count=%d" % size, b"omitted=0"] + items)
    check_rpm(span, lane, cpu, duration, anchors, True, None if cpu else history)


def check_waiters(rows, lanes, require_ipi=False, require_rpm=False, require_first=False):
    """Match the two CPUs independently. The waiter can resume inside complete()."""
    events = {}
    count = 0
    summary = None
    first = []
    expect_first = require_first or any(row.startswith(b"first ") for row in rows)
    expect_pm = expect_first or require_rpm or any(row.startswith(b"rpm ") for row in rows)
    pm = []
    mask = None
    expect_ipi = expect_pm or require_ipi or any(row.startswith(b"ipi ") for row in rows)
    ipi_end = None
    for row in rows:
        if row.startswith(b"first "):
            if len(pm) != 2 or len(first) >= 2:
                raise ValueError("orphan first request row")
            first.append(row)
            continue
        if row.startswith(b"rpm "):
            if ipi_end is None or len(pm) >= 2:
                raise ValueError("orphan runtime PM row")
            pm.append(row)
            continue
        if row.startswith(b"ipi "):
            if summary is None or ipi_end is not None:
                raise ValueError("orphan or duplicate IPI summary")
            ipi_end = check_ipi(row, lane, offsets, total, require_ipi or require_rpm or require_first)
            border = re.search(rb" send:\d+@\d+/(\d+)", row)
            before = int(border[1]) if border else 0
            sends = [(int(c), int(t)) for c, t in re.findall(rb" send:(\d+)@(\d+)/", row)]
            continue
        if row.startswith(b"waiter "):
            match = re.fullmatch(
                rb"waiter lane=(\d+) tid=[1-9]\d* send_cpu=(\d+) result_cpu=(\d+) "
                rb"moved=([01]) count=(\d+) omitted=(\d+)((?: (?:out:[01]|in:6|"
                rb"(?:wake|waking|move|irq|end|idle):\d+)@\d+)*)", row)
            if not match or not events or summary is not None:
                raise ValueError("unexpected waiter summary")
            lane, sender, result, moved, total, skipped = map(int, match.groups()[:6])
            waiter_edges = match[7].split()
            offsets = [int(edge.split(b"@")[1]) for edge in match[7].split()]
            if (lane != count + 1 or len(offsets) != min(total, 12) or
                    skipped != total - len(offsets) or offsets != sorted(offsets) or
                    (not moved and (sender != result or b" move:" in row))):
                raise ValueError("invalid waiter edge accounting")
            transitions = [(int(v), int(t)) for v, t in re.findall(rb" idle:(\d+)@(\d+)", row)]
            summary = sender, result, moved, max(offsets, default=0)
            continue
        if events and row.startswith(b"edges ") and b" part=pre_parent " in row:
            edge = re.search(rb" exit:\d+@(\d+)\.(\d{6})", row)
            if edge:
                first_exit = int(edge[1])*1000000 + int(edge[2]) - origin
        match = re.match(rb"(\d+)\.(\d{6}) cpu=(\d+) uic_(\w+) cmd=2 arg1=(0x15[68]00000) ", row+b" ")
        if not match:
            continue
        stamp = int(match[1])*1000000 + int(match[2])
        cpu, name = int(match[3]), match[4]
        if name == b"dispatch":
            if events:
                raise ValueError("overlapping waiter windows")
            first_exit = None
            attr, origin = match[5], stamp
        if not events and name != b"dispatch":
            raise ValueError("orphan waiter event")
        if match[5] != attr or name in events or (events and stamp < last):
            raise ValueError("unordered or mismatched waiter event")
        if name == b"sent":
            command = [(cpu, stamp - origin)]
            history = idle_history(row, stamp) if b" idle_state=" in row else None
        events[name] = cpu
        last = stamp
        if name != b"read_result":
            continue
        order = list(events)
        required = b"dispatch sent resumed wait_lock clear cleared read_result".split()
        signal = b"reply signal signalled".split()
        if (not summary or [k for k in order if k in required] != required or
                (b"reply" in events or row.endswith(b" ret=0")) and
                ([k for k in order if k in signal] != signal or
                 len({events[k] for k in signal}) != 1) or
                (b"reply" not in events and any(k in events for k in signal))):
            raise ValueError("incomplete waiter sequence")
        if expect_ipi and (ipi_end is None or ipi_end > stamp - origin):
            raise ValueError("missing or out-of-window IPI summary")
        if expect_pm:
            if len(pm) != 2 or (expect_first and len(first) != 2):
                raise ValueError("missing runtime PM row")
            for line, core, anchors in ((pm[0], 0, command), (pm[1], 6, sends)):
                current = check_rpm(line, count + 1, core, stamp - origin, anchors,
                                    require_rpm, transitions if core else history)
                if expect_first:
                    check_first(first[int(bool(core))], line, anchors, stamp - origin, require_first,
                                history, waiter_edges, before, first_exit)
                if mask is not None and current != mask:
                    raise ValueError("runtime PM mask changed")
                mask = current
            pm.clear()
            first.clear()
        ipi_end = None
        sender, result, moved, offset = summary
        if (events[b"sent"] != sender or result != cpu or offset > stamp-origin or
                (not moved and any(events[k] != cpu for k in required))):
            raise ValueError("waiter CPU or timestamp mismatch")
        count += 1
        events.clear()
        summary = None
    if count != lanes or events or summary:
        raise ValueError("missing waiter window")


def decode(data, require_accounting=False, require_history=False, require_waiter=False, require_ipi=False, require_rpm=False,
           require_first=False):
    rows = []
    seq = 0
    ended = False
    for line in data.splitlines():
        if b"UFS86 " not in line:
            continue
        match = re.fullmatch(rb"(\d+) (data|end) (\d+) ([ -~]{1,870})", line.split(b"UFS86 ", 1)[1])
        if not match or ended or int(match[1]) != seq + 1:
            raise ValueError("invalid or out-of-order startup batch")
        seq += 1
        parts = match[4].split(b"|")
        if parts.pop() or not all(parts):
            raise ValueError("incomplete startup row")
        rows.extend(parts)
        if int(match[3]) != len(rows):
            raise ValueError("startup row count mismatch")
        ended = match[2] == b"end"
    waiter = require_first or require_rpm or require_ipi or require_waiter or any(
        row.startswith((b"waiter ", b"ipi ", b"rpm ", b"first ")) or b" uic_resumed " in row for row in rows)
    profile = b"24" if waiter else b"21"
    if not ended or len(rows) < 4 or rows[-1] != b"timing profile probes=" + profile + b" missed=0":
        raise ValueError("missing final batch or invalid probe profile")
    route = re.fullmatch(rb"delivery leaf=([1-9]\d*) paired=([1-9]\d*) closed=\2", rows[-3])
    summary = re.fullmatch(
        rb"timing entries=([1-9]\d*)/\1 parsed=\1 selected=(\d+) malformed=0 lost=0 lanes=([1-4]) complete=1",
        rows[-2])
    if not route or not summary or not 1 <= int(summary[2]) <= 192:
        raise ValueError("incomplete startup capture or unpaired route")
    events = sum(bool(re.match(rb"\d+\.\d+ cpu=", row)) for row in rows[:-3])
    if events != int(summary[2]):
        raise ValueError("startup event count mismatch")
    history = waiter or require_history or any(b"entry_age_us=" in row for row in rows)
    if history or require_accounting or any(b"requested_us=" in row for row in rows):
        check_accounting(rows[:-3], int(summary[3]))
    if history:
        check_history(rows[:-3], int(summary[3]))
    if waiter:
        check_waiters(rows[:-3], int(summary[3]), require_ipi, require_rpm, require_first)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("console", type=Path)
    parser.add_argument("other", nargs="?", type=Path, help="compare another copy")
    parser.add_argument("--output", type=Path, help="create a private decoded log")
    parser.add_argument("--require-accounting", action="store_true", help="require v87 CPU 0 phase totals")
    parser.add_argument("--require-history", action="store_true", help="require v89 idle ages at every send")
    parser.add_argument("--require-first", action="store_true", help="require v93 send snapshots despite later wraps")
    parser.add_argument("--require-rpm", action="store_true", help="require v92 filters and complete state 1 pairs")
    parser.add_argument("--require-ipi", action="store_true", help="require v91 filters and untruncated windows")
    parser.add_argument("--require-waiter", action="store_true", help="require v90 sender and completion evidence")
    args = parser.parse_args()
    try:
        report = decode(args.console.read_bytes(), args.require_accounting, args.require_history, args.require_waiter,
                        args.require_ipi, args.require_rpm, args.require_first)
        if args.other and report != decode(args.other.read_bytes()):
            raise ValueError("startup copies differ")
        if args.output:
            import os
            with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as out:
                for row in report:
                    out.write(b"UFS UIC " + row + b"\n")
        print(*(row.decode("ascii") for row in report[-3:]), sep="\n")
    except ValueError as error:
        parser.error(str(error))

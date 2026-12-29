#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare private D1 SYSTEM_LAST_KMSG dumps without printing raw logs."""
import argparse
from pathlib import Path
import re
import runpy


idle_history = runpy.run_path(str(Path(__file__).with_name("check-stock-ufs-idle.py")))["idle_history"]


HEADER = re.compile(rb"^20\d\d-\d\d-\d\d [^\n]* SYSTEM_LAST_KMSG \([^\n]*\)\r?\n", re.M)
TOKEN = re.compile(rb"\btrial=([0-9a-f]{32})\b")
BATCH = re.compile(rb"UFS(?:69|85|88|89) (\d+) (live|data|end|tail) (\d+) trial=[0-9a-f]{32} (.+)")


def records(data):
    entries = HEADER.split(data)[1:]
    if not entries:
        raise ValueError("missing DropBox entries")
    return entries


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def segment(text, start, end, leaf, state, accounting):
    text, sep, totals = text.partition("/")
    require(bool(sep) == accounting, "wrong activity format")
    header, *edges = text.split(";")
    require(re.fullmatch(r"\d+,\d+,\d+,\d+", header), "invalid activity counts")
    irq, enter, leave, gap = map(int, header.split(","))
    total = irq + enter + leave
    skip = max(total - 4, 0)
    require(total <= 999999 and gap <= end - start and len(edges) <= 7,
            "invalid activity bounds")
    seen = {}
    counts = dict(I=irq, E=enter, X=leave)
    extra = set()
    for edge in edges:
        m = re.fullmatch(r"([IEX])(\d+)@(\d+):(\d+)", edge)
        require(m, "bad activity sample")
        kind = m[1]
        i, at, value = map(int, m.groups()[1:])
        require(0 < i <= total and i not in seen and start <= at <= end,
                "invalid ordinal or timestamp")
        require(dict(I=0 < value <= 999999 and value != leaf,
                     E=value <= 255, X=value == 0)[kind], "bad activity value")
        if i <= skip:
            require(kind not in extra, "duplicate last sample")
            extra.add(kind)
        seen[i] = (at, kind)
    tail = list(range(skip+1, total+1))
    require(list(seen)[-len(tail):] == tail, "incomplete or unordered event tail")
    for kind, count in counts.items():
        samples = [i for i, (_, k) in seen.items() if k == kind]
        require(bool(count) == bool(samples) and len(samples) <= count and
                (skip or len(samples) == count), "activity count mismatch")
        if kind in extra:
            require(len(samples) == 1 and samples[0] >= count, "stale last sample")
    times = [start] + [seen[i][0] for i in sorted(seen)] + [end]
    gaps = [b-a for a, b in zip(times, times[1:])]
    require(min(gaps) >= 0 and (skip or max(gaps) == gap), "activity timing mismatch")
    detail = f"{text} omitted_from_tail={skip}"
    if accounting:
        require(re.fullmatch(r"\d+,\d+,\d+", totals), "invalid idle accounting")
        durations = list(map(int, totals.split(",")))
        require(sum(durations) == end-start, "idle duration mismatch")
        # IRQs never change idle state. If idle edges were evicted, the
        # retained last-of-kind records still determine the next segment's
        # initial state. Only charge intervals with known transitions.
        initial_unknown = state == 2
        transitions = [(i, t, k) for i, (t, k) in sorted(seen.items()) if k != "I"]
        complete = len(transitions) == enter + leave
        lower = [0, 0, 0]
        prev, prev_index = start, 0
        for i, at, kind in transitions:
            if complete or (prev_index > skip):
                lower[state] += at-prev
            state = int(kind == "X")
            prev, prev_index = at, i
        lower[state] += end-prev
        require(all(a >= b for a, b in zip(durations, lower)), "idle edge mismatch")
        if durations[2]:
            require(initial_unknown and (not transitions or durations[2] <= transitions[0][1]-start),
                    "unexpected unknown interval")
        detail += " requested_us={} outside_us={} unknown_us={}".format(*durations)
    return detail, state


def activity(rows, accounting=False, history=False):
    # Validate routing from the raw rows, independently of the provisional
    # parent used by the reader. A post-wl_end tail is never a substitute.
    parsed = []
    for row in rows:
        m = re.fullmatch(rb"(\d+)\.(\d{6})/(\d+) (\w+) (.*)", row)
        require(m, "malformed activity row")
        parsed.append((int(m[1])*1000000+int(m[2]), int(m[3]), m[4], m[5]))

    def indices(name, selector=b""):
        return [i for i, (_, _, event, body) in enumerate(parsed)
                if event == name and selector in body]


    def one(name, selector=b""):
        hits = indices(name, selector)
        require(len(hits) == 1, f"missing or duplicate {name.decode()}")
        return hits[0]

    def field(i, key):
        hits = re.findall(rb"(?:^| )"+key+rb"=(-?\d+|0x[0-9a-fA-F]+)(?= |$)", parsed[i][3])
        require(len(hits) == 1, "missing or duplicate field")
        return int(hits[0], 0)

    leaf = field(one(b"tracing_mark_write"), b"irq")
    attr = b"arg1=0xd0850000"
    prev = b"arg1=0x81180000"
    send = one(b"uic_sent", attr)
    result = one(b"uic_read_result", attr)
    end = one(b"wl_end")
    order = [one(b"wl_begin"), one(b"uic_sent", prev), one(b"uic_reply", prev),
             one(b"uic_read_result", prev), one(b"suspend_call"), one(b"uic_dispatch", attr),
             send, one(b"uic_wait_lock", attr), one(b"uic_clear", attr),
             one(b"uic_cleared", attr), result, one(b"suspend_ret"), end]
    require(order == sorted(order) and field(order[3], b"ret") == 0 and
            field(send, b"cmd") == 2 and field(send, b"arg3") == 1, "bad command chain")
    require(leaf > 0 and field(order[4], b"arg1") == 0xd0850000 and
            field(order[4], b"arg3") == 1 and field(order[5], b"arg3") == 1 and
            field(order[5], b"cmd") == 2, "wrong suspend command")
    base = parsed[send][0]
    ret = field(result, b"ret")
    expired = indices(b"uic_expired", attr)
    require(len(expired) <= 1 and (not expired or send < expired[0] < order[7])
            and ret in (0, -110) and (ret == 0 or expired)
            and field(order[-2], b"ret") == ret, "bad timeout chain")
    cuts = [(send, "S")] + [(i, "X") for i in expired]
    parents = [i for i in indices(b"gia_irq_handler_entry") if send < i < end]
    stop = end
    outcome = "no_parent_before_end"
    if parents:
        parent = parents[0]
        cuts.append((parent, "P"))
        exits = [i for i in indices(b"gia_irq_handler_exit") if parent < i < end]
        require(exits, "unclosed parent")
        close = exits[0]
        stop = max(result, close)
        require(len(parents) == 1 or parents[1] > stop, "overlapping parents")

        def inside(*names):
            hits = [i for name in names for i in indices(name) if parent < i < close]
            require(len(hits) == 1, "missing or ambiguous handler")
            return hits[0]

        action = inside(b"irq_handler_entry")
        entry = inside(b"uic_enter")
        status = inside(b"uic_irq")
        ack = inside(b"uic_before_ack")
        branch = inside(b"uic_present", b"uic_absent")
        leave = inside(b"uic_exit")
        require(action < entry < inside(b"uic_before_is") < inside(b"uic_first_is")
                < status < ack < inside(b"uic_after_ack") < inside(b"uic_lock")
                < inside(b"uic_locked") < branch < leave and
                all(parsed[i][1] == parsed[parent][1] for i in
                    (action, entry, status, ack, branch, leave, close)) and
                field(parent, b"virq") == field(close, b"virq") and
                field(action, b"irq") == field(entry, b"irq") == leaf, "bad UFS route")
        require(field(status, b"status") & field(status, b"enable") &
                field(ack, b"pending") & field(branch, b"pending") & 0x400,
                "no enabled UIC completion")
        if parsed[branch][2] == b"uic_present":
            reply = one(b"uic_reply", attr)
            require(branch < reply < leave and parsed[reply][1] == parsed[parent][1]
                    and field(reply, b"cmd") == 2, "wrong command reply")
            outcome = "matched_reply"
        else:
            require(expired and ret == -110 and order[8] < branch and not indices(b"uic_reply", attr),
                    "ambiguous cleared slot")
            outcome = "cleared_slot_unattributed"
    else:
        require(expired and ret == -110, "missing successful parent")
    for name in (b"irq_handler_entry", b"uic_enter", b"uic_exit", b"gia_irq_handler_exit"):
        require(len([i for i in indices(name) if send < i <= stop]) == int(bool(parents)),
                "unpaired action or IRQ")
    summary = parsed[end][3].decode("ascii").split()
    require(len(summary) == len(cuts)+2 and re.fullmatch(r"idle=(-[12]|\d{1,3})", summary[0])
            and int(summary[0][5:]) <= 255 and summary[1] == f"stop={parsed[stop][0]-base}", "bad shutdown boundary")
    parts = [outcome, f"result={ret}", summary[0], summary[1]]
    state = {-2: 2, -1: 1}.get(int(summary[0][5:]), 0)
    cuts.sort()
    for token, (i, label), (j, _) in zip(summary[2:], cuts, cuts[1:]+[(stop, "")], strict=True):
        require(token.startswith(label+"="), "wrong activity segment")
        detail, state = segment(token[2:], parsed[i][0]-base, parsed[j][0]-base,
                                leaf, state, accounting)
        parts.append(f"{label}+{parsed[i][0]-base}:{detail}")
    if history:
        for index, label in ((order[1], "8118"), (send, "d085")):
            state, age, entry = idle_history(parsed[index][3], parsed[index][0])
            if index == send:
                require(state == int(summary[0][5:]), "shutdown initial state mismatch")
            parts.append(f"{label} idle_state={state} state_age_us={age} entry_age_us={entry}")
    return " ".join(parts)


def clock_timing(rows, allow_silent=False):
    # The transport may fail before the driver consumes a firmware reply.
    # Require exactly one transaction so concurrent callers cannot be joined.
    events = []
    leaf = None
    irqs = []
    sent = None
    previous = 0
    closed = False
    for row in rows:
        match = re.fullmatch(rb"(\d+)\.(\d{6})/\d+ (\w+) (.*)", row)
        if not match:
            raise ValueError("malformed shutdown row")
        sec, us, name, body = match.groups()
        now = int(sec) * 1000000 + int(us)
        if now < previous:
            raise ValueError("non-monotonic shutdown rows")
        previous = now
        if name == b"tracing_mark_write":
            leaf = body
        if name == b"uic_sent" and b"arg1=0xd0850000" in body:
            if sent is not None:
                raise ValueError("duplicate DME send")
            sent = now
        if name == b"irq_handler_entry" and sent is not None:
            if body != leaf:
                raise ValueError("unexpected UFS IRQ")
            irqs.append(now)
        if name == b"wl_end":
            closed = True
        if not closed and (name == b"device_off" or name.startswith(b"clk_")):
            events.append((name, now, body))
    if sent is None or (not allow_silent and not irqs) or not re.fullmatch(rb"irq=[1-9]\d*", leaf or b""):
        raise ValueError("missing DME send or leaf IRQ")
    names = [name for name, _, _ in events]
    if names[:3] != [b"device_off", b"clk_request", b"clk_transport"] or events[0][1] < sent:
        raise ValueError("missing or ambiguous device-off clock request")
    flags = re.fullmatch(rb"active=1 flags=0x([0-9a-fA-F]+)", events[0][2])
    if not flags or not int(flags[1], 16) & 8:
        raise ValueError("device-off clock path not confirmed")
    prefix = rb"lpcm=8 id=0 op=1 "
    if not re.fullmatch(prefix + rb"cmd=0x0*1000802 arg1=0x0*1", events[1][2]):
        raise ValueError("expected GPIO reference clock disable")

    def status(index):
        result = re.fullmatch(prefix + rb"ret=(-?\d+)", events[index][2])
        if not result:
            raise ValueError("unmatched clock status")
        return int(result[1])

    rc = status(2)
    if names[3:] != ([] if rc < 0 else [b"clk_reply"]):
        raise ValueError("missing, duplicate or unexpected firmware reply")
    reply = "unavailable" if rc < 0 else str(status(3))
    times = " ".join(f"{name.decode()}_us={t-sent}" for name, t, _ in events)
    return (f"{leaf.decode()} irq_us={','.join(str(t-sent) for t in irqs)} "
            f"{times} transport={rc} firmware={reply}")


def check(before, after):
    known = set(TOKEN.findall(before))
    records(before)
    candidates = []
    for entry in records(after):
        lines = [line for line in entry.splitlines() if
                 re.search(rb"UFS(?:69|85|88|89) ", line) or b"grizzly-reset: trial=" in line or
                 (b"timed warm return requested" in line and b"trial=" in line)]
        if not lines:
            continue
        ids = set(TOKEN.findall(b"\n".join(lines)))
        if not ids or any(len(TOKEN.findall(line)) != 1 for line in lines):
            if entry not in before:
                raise ValueError("missing or malformed trial ID")
            continue
        if ids <= known:
            continue
        if len(ids) != 1:
            raise ValueError("mixed trial IDs")
        candidates.append((entry, lines))
    if len(candidates) != 1:
        raise ValueError(f"expected one new trial, found {len(candidates)}")
    entry, lines = candidates[0]
    versions = {v for line in lines for v in re.findall(rb"UFS(69|85|88|89) ", line)}
    require(len(versions) == 1, "missing or mixed collector versions")
    modern = b"69" not in versions
    seq = count = 0
    rows = []
    ended = False
    for line in lines:
        if not re.search(rb"UFS(?:69|85|88|89) ", line):
            continue
        match = BATCH.search(line)
        if not match:
            raise ValueError("incomplete or malformed collector stream")
        number, state, total, body = match.groups()
        seq += 1
        count += body.count(b"|")
        if (int(number) != seq or seq > 9 or int(total) != count or
                not body.endswith(b"|") or (seq == 1) != (state == b"live") or
                ended != (state == b"tail")):
            raise ValueError("collector sequence, boundary or row count mismatch")
        rows.extend(body.split(b"|")[:-1])
        if state == b"end":
            if b" wl_end idle=" not in body.split(b"|")[-2]:
                raise ValueError("missing checked shutdown boundary")
            ended = True
    if not ended:
        raise ValueError("no checked shutdown boundary")
    if any(b"reboot_returned=" in line or b"wait_errno=" in line for line in lines):
        raise ValueError("timer reported a wait or reboot error")
    if (sum(b"pre_shutdown mode=warm" in line for line in lines) != 1 or
            sum(b"timed warm return requested deadline_s=120 outer_binds_verified=0" in line
                for line in lines) != 1):
        raise ValueError("warm policy or 120-second request unconfirmed")
    detail = activity(rows, b"85" not in versions, b"89" in versions) if modern else ""
    return (f"fresh batches={seq} rows={count} {clock_timing(rows, modern)} {detail} "
            f"arm_seen={b'armed deadline_s=120 clock=boottime' in entry} "
            f"restart_seen={b'reboot: Restarting system' in entry} "
            f"context_saved={b'gcdd: context saved' in entry} "
            f"truncated={b'[[TRUNCATED]]' in entry}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        print(check(args.before.read_bytes(), args.after.read_bytes()))
    except ValueError as exc:
        parser.exit(1, f"inconclusive: {exc}\n")

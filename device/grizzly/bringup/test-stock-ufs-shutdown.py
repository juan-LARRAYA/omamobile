#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay synthetic D1 shutdown records. No tracefs mount or device needed."""
from pathlib import Path
import re
import runpy
import select
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def capture(timeout):
    rows = []

    def emit(name, args="", cpu=3, probe=True):
        site = "(private+0x100 [ufs]) " if probe else ""
        rows.append(f" private-1 [{cpu:03}] d.... 120.{len(rows):06}: {name}: {site}{args}\n")

    def irq(selector, late):
        parent = "dev_name=private@3c272040, hwirq=410, virq=69"
        emit("gia_irq_handler_entry", parent, 0, False)
        emit("irq_handler_entry", "irq=365 name=ufshcd", 0, False)
        emit("uic_enter", "irq=365", 0)
        emit("uic_before_is", "budget=32", 0)
        emit("uic_first_is", "status=0x400", 0)
        emit("uic_irq", "status=0x400 enable=0x171ef5", 0)
        emit("uic_before_ack", "status=0x400 pending=0x400", 0)
        for event in ("after_ack", "lock", "locked", "absent" if late else "present"):
            emit("uic_" + event, "pending=0x400", 0)
        if not late:
            emit("uic_reply", selector + " arg2=0x0 arg3=0x0", 0)
        emit("uic_exit", "handled=1", 0)
        emit("gia_irq_handler_exit", parent, 0, False)

    emit("tracing_mark_write", "grizzly89", probe=False)
    emit("wl_begin")
    for attr in ("8118", "d085"):
        late = timeout and attr == "d085"
        selector = f"cmd=2 arg1=0x{attr}0000"
        if attr == "d085":
            emit("suspend_call", "arg1=0xd0850000 arg3=0x1")
        args = selector + " arg2=0x0 arg3=0x" + str(int(attr == "d085"))
        emit("uic_dispatch", args)
        emit("uic_sent", args)
        if late:
            emit("uic_expired", selector)
        else:
            irq(selector, False)
        ret = "ret=-110" if late else "ret=0"
        for event in ("wait_lock", "clear", "cleared"):
            emit("uic_" + event, selector + " " + ret)
        emit("uic_read_result", args + " " + ret)
        if attr == "d085":
            emit("suspend_ret", ret)
        if late:
            irq(selector, True)
    emit("device_off", "active=1 flags=0x8")
    clk = "lpcm=8 id=0 op=1 "
    emit("clk_request", clk + "cmd=0x1000802 arg1=0x1")
    emit("clk_transport", clk + "ret=0")
    emit("clk_reply", clk + "ret=-13")
    emit("wl_end")
    return "".join(rows)


with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "replay"
    subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-DREPLAY",
                    HERE / "stock-ufs-shutdown.c", "-o", exe], check=True)

    names = re.findall(r"^    stock_ufs_uic_add (\w+)", (HERE / "stock-ufs-shutdown.sh").read_text(), re.M)
    shared = (HERE / "stock-ufs-uic-trace.sh").read_text().split("stock_ufs_uic_timing_enable() {")[1].split("\n}")[0]
    names += re.findall(r"^    stock_ufs_uic_add (\w+)", shared, re.M)
    assert len(set(names)) == len(names) == 29
    profile = Path(tmp) / "kprobe_profile"
    good = "".join(f"{name:44} 1 0\n" for name in sorted(names))
    profile.write_text(good)

    marker = Path(tmp) / ".timer-armed"
    trial = "0123456789abcdef" * 2
    for invalid in ("", trial[:-1], trial + "0", "X" * 32, "0" * 31 + "\0"):
        marker.write_text(invalid)
        bad = subprocess.run([exe, "365"], input=capture(False), cwd=tmp, text=True, capture_output=True)
        assert bad.returncode and not bad.stdout
    marker.write_text(trial)

    def replay(data, ok, ignored=0):
        result = subprocess.run([exe, "365"], input=data, cwd=tmp, text=True, capture_output=True)
        assert result.returncode == int(not ok), result.stdout
        assert "private" not in result.stdout and "ufshcd" not in result.stdout
        records = result.stdout.splitlines()
        assert len(records) <= 9
        count = 0
        for seq, record in enumerate(records, 1):
            assert len(record) < 960
            count += record.count("|")
            assert record.startswith(f"<6>UFS89 {seq} ")
            assert int(record.split()[3]) == count
            assert record.split()[4] == f"trial={trial}"
        if ok:
            assert count == len(data.splitlines()) - ignored
            assert " live " in records[0]
            boundary, = [r for r in records if " end " in r]
            assert " wl_end idle=" in boundary and boundary.endswith("|")
            assert all(" tail " in r for r in records[records.index(boundary)+1:])
        else:
            assert " incomplete " in records[-1]
        return result.stdout

    assert "uic_reply cmd=2 arg1=0xd0850000" in replay(capture(False), True)
    trace = capture(True)
    output = replay(trace, True)
    assert output.index("uic_expired") < output.index("suspend_ret ret=-110") < output.index("uic_absent")
    # A clock rollback can change every DropBox header without a new boot.
    check = runpy.run_path(str(HERE / "check-stock-ufs-shutdown.py"))["check"]
    header = "2026-10-27 03:39:18 SYSTEM_LAST_KMSG (compressed text, 1 bytes)\n"
    old = header + "earlier fixture\n"
    pre = f"grizzly-reset: trial={trial} pre_shutdown mode=warm\n"
    request = ("grizzly-composer: timed warm return requested deadline_s=120 "
               f"outer_binds_verified=0 trial={trial}\n")
    record = (header + "[[TRUNCATED]]\n" + pre + output.splitlines(True)[0] + request +
              output.split("\n", 1)[1] + "reboot: Restarting system\n")
    assert "restart_seen=True" in check(old.encode(), (old + record).encode())
    assert "restart_seen=False" in check(old.encode(), record.split("reboot:")[0].encode())
    summary = check(old.encode(), record.encode())
    assert "irq=365 irq_us=" in summary and "transport=0 firmware=-13" in summary
    assert "clk_request_us=" in summary and "clk_reply_us=" in summary
    assert "firmware=0 " in check(old.encode(), record.replace("ret=-13", "ret=0").encode())
    no_reply = "".join(line for line in trace.splitlines(True) if "clk_reply:" not in line)
    failed = no_reply.replace("op=1 ret=0", "op=1 ret=-110")
    failed_record = record.replace(output.split("\n", 1)[1], replay(failed, True).split("\n", 1)[1])
    assert "transport=-110 firmware=unavailable" in check(old.encode(), failed_record.encode())
    stale = record.replace("2026-10-27", "2026-11-12")
    for before, after in (
        (old, record.replace(output.split("\n", 1)[1], replay(no_reply, True).split("\n", 1)[1])),
        (old, record.replace("op=1 ret=0", "op=1 ret=-110")),
        (old, record.replace("clk_transport", "clk_request")),
        (old, record.replace("flags=0x8", "flags=0x0")),
        (old, record.replace("lpcm=8", "lpcm=7")),
        (old, record.replace("cmd=0x1000802", "cmd=0x2000802")),
        (old, record.replace("irq=365", "irq=99", 1)),
        (record, stale), (old, old), (old, record + record),
        (old, record.replace(trial, "a" * 32, 1)),
        (old, record.replace(trial, "unavailable")),
        (old, record.replace("mode=warm", "mode=unknown")),
        (old, record.replace(request, "")),
        (old, record.replace("UFS89 2 ", "UFS89 8 ")),
        (old, record.replace(" end ", " data ")),
        (old, record + f"grizzly-reset: trial={trial} reboot_returned=-1 errno=5\n"),
    ):
        try:
            check(before.encode(), after.encode())
        except ValueError:
            continue
        raise AssertionError("accepted stale or incomplete reset evidence")
    print("trial ID, stale DropBox, reset evidence and mixed-stream checks passed")

    # Insert non-leaf events between existing rows, in microseconds.
    def activity(data, event, after, offset=1):
        lines = data.splitlines(keepends=True)
        index = next(i for i, line in enumerate(lines) if after in line)
        time = int(lines[index].split("120.")[1][:6]) + offset
        lines.insert(index + 1, f" private-1 [000] d.... 120.{time:06}: {event}\n")
        return "".join(lines)

    spaced = re.sub(r"120\.(\d{6}):", lambda m: f"120.{int(m[1])*10:06}:", trace)
    send = "uic_sent: (private+0x100 [ufs]) cmd=2 arg1=0xd085"
    other = "irq_handler_entry: irq=42 name=private"
    entry = "cpu_idle: state=1 cpu_id=0"
    leave = "cpu_idle: state=4294967295 cpu_id=0"
    sample = activity(spaced, entry, "wl_begin")
    sample = activity(sample, other, send, 8)
    sample = activity(sample, entry, send, 4)
    sample = activity(sample, leave, send, 2)
    sample = activity(sample, other, "uic_expired", 3)
    sample = activity(sample, leave, "uic_exit", 2)
    result = replay(sample, True, 6)
    def validate(output):
        return check(old.encode(), (header + pre + request + output).encode())

    detail = validate(result)
    assert "requested_us=6 outside_us=4 unknown_us=0" in detail
    assert "requested_us=60 outside_us=0 unknown_us=0" in detail
    assert "requested_us=120 outside_us=0 unknown_us=0" in detail
    assert "idle=-1 stop=190 S+0:1,1,1,4;X1@2:0;E2@4:1;I3@8:42" in detail
    assert "X+10:1,0,0,57;I1@13:42" in detail and "P+70:0,0,0,120" in detail
    assert "matched_reply result=0 idle=-2" in validate(replay(capture(False), True))
    assert "cleared_slot_unattributed result=-110" in validate(output)

    # The same four-event tail and maximum gap can hide different
    # durations. Keep the requested state across expiry and parent.
    histories = []
    for offsets, expected in (((1, 2, 3, 4, 6, 7, 8, 9), 4),
                              ((1, 3, 3, 5, 6, 7, 8, 9), 6)):
        data = spaced
        for i, offset in reversed(list(enumerate(offsets))):
            data = activity(data, entry if i % 2 == 0 else leave, send, offset)
        data = activity(data, leave, "wl_begin")
        report = validate(replay(data, True, 9))
        histories.append(report.split(" requested_us=")[0])
        assert f"requested_us={expected} outside_us={10-expected} unknown_us=0" in report
    assert histories[0] == histories[1] and "omitted_from_tail=4" in histories[0]
    assert "requested_us=0 outside_us=0 unknown_us=1 " in validate(output)
    assert "8118 idle_state=1" in detail and "d085 idle_state=-1" in detail
    assert "entry_age_us=-1" in validate(output)
    for offset in (0, 7):
        prior = activity(spaced, entry, "uic_dispatch: (private+0x100 [ufs]) cmd=2 arg1=0xd085", 10-offset)
        annotated = replay(prior, True, 1)
        assert f"d085 idle_state=1 state_age_us={offset} entry_age_us={offset}" in validate(annotated)
    plain = re.sub(r" idle_state=-?\d+ state_age_us=-?\d+ entry_age_us=-?\d+", "", result)
    assert "requested_us=" in validate(plain.replace("UFS89 ", "UFS88 "))
    legacy = re.sub(r"/[0-9]+,[0-9]+,[0-9]+", "", plain).replace("UFS89 ", "UFS85 ")
    assert "requested_us=" not in validate(legacy)

    # Move the second parent ahead of expiry. The device handler still
    # runs after the waiter clears its slot. Exercise equal timestamps.
    lines = spaced.splitlines(True)
    pos = next(i for i, line in enumerate(lines) if "uic_expired:" in line)
    idx = next(i for i in range(pos, len(lines)) if "gia_irq_handler_entry:" in lines[i])
    lines.insert(pos, re.sub(r"120\.\d+:", lines[pos].split()[3], lines.pop(idx)))
    moved = activity("".join(lines), other, "uic_expired", 0)
    detail = validate(replay(moved, True, 1))
    assert "P+10:0,0,0,0" in detail and "X+10:1,0,0,180;I1@10:42" in detail

    # A long burst must leave the last idle transitions and ordered tail
    # intact without consuming more output rows or leaking action names.
    burst = next(line for line in sample.splitlines(True) if other in line)
    noisy = sample.replace(burst, burst * 30000)
    packed = replay(noisy, True, 30005)
    detail = validate(packed)
    assert "S+0:30000,1,1,4;E2@4:1;X1@2:0;I29999@8:42" in detail
    assert "I30002@8:42 omitted_from_tail=29998" in detail and "private" not in packed
    for damaged in (plain, result.replace("UFS89 2", "UFS88 2"),
                    result.replace("idle_state=-1", "idle_state=1"),
                    annotated.replace("entry_age_us=7", "entry_age_us=0"),
                    result.replace("/6,4,0", ""), result.replace("/6,4,0", "/5,5,0"),
                    result.replace("/6,4,0", "/6,5,0"), result.replace("UFS89 2", "UFS85 2"),
                    result.replace("I3@8", "I3@18"), result.replace("X1@2", "X2@2"),
                    result.replace("X1@2:0", "X1@2:1"), result.replace("I3@8:42", "I3@8:365"),
                    result.replace(" P=", " S="), result.replace("stop=190", "stop=189"),
                    result.replace("UFS89 2", "UFS69 2"), result.replace("uic_absent", "uic_present"),
                    result.replace("status=0x400 enable=0x171ef5", "status=0x400 enable=0x40"),
                    result.replace("gia_irq_handler_exit virq=69", "gia_irq_handler_exit virq=70"),
                    result.replace("/0 uic_enter", "/2 uic_enter"),
                    result.replace(" uic_expired ", " uic_unknown ")):
        try:
            validate(damaged)
        except ValueError:
            continue
        raise AssertionError("accepted inconsistent CPU activity or UFS route")
    print("both boundary orders, tied events, 30000 actions and damaged rows checked")
    for invalid in (entry.replace("cpu_id=0", "cpu_id=1"), entry + "x",
                    "irq_handler_entry: irq=365 name=private", "LOST EVENTS"):
        replay(activity(spaced, invalid, send), False)
    replay(activity(spaced, other, send, 15), False)
    replay(sample.replace("[000] d....", "[001] d...."), False)
    for damaged in (trace[:-3], trace.split("wl_end")[0], trace.replace("irq=365", "irq=364"),
                    trace.replace("wl_end", "LOST EVENTS"), trace.replace("ret=-110", "ret=private"),
                    trace.replace("grizzly89", "wrong"), trace.replace("wl_begin", "wl_end"),
                    trace + trace, trace + "x" * 2048):
        replay(damaged, False)
    for broken in (good.replace("1 0", "1 1", 1), good[:-1], good.split("\n", 1)[1],
                   good.replace("wl_end", "wl_begin"), good.replace("wl_begin", "unknown"),
                   good.replace("1 0", "0 0"), good + "extra 1 0\n"):
        profile.write_text(broken)
        assert " end " not in replay(trace, False)
    profile.unlink()
    assert " end " not in replay(trace, False)
    profile.write_text(good)

    # Move the late IRQ beyond wl_end and keep stdin open until confirmation.
    lines = trace.splitlines(keepends=True)
    split = max(i for i, line in enumerate(lines) if "gia_irq_handler_entry" in line)
    head = "".join(lines[:split] + [lines[-1]])
    tail = "".join(lines[split:-1])
    assert " tail " in replay(head + tail, True)
    assert "no_parent_before_end" in validate(replay("".join(lines[:split] + lines[-5:]), True))
    assert " end " in replay(head + "LOST EVENTS\n", False)
    with subprocess.Popen([exe, "365"], cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          bufsize=0) as proc:
        try:
            proc.stdin.write(head.encode())
            output = b""
            while b" end " not in output:
                assert select.select([proc.stdout], [], [], 2)[0], "confirmation waited for EOF"
                chunk = proc.stdout.read(4096)
                assert chunk
                output += chunk
            assert b" wl_end idle=" in output and output.endswith(b"|\n") and proc.poll() is None
            rest, _ = proc.communicate(tail.encode(), timeout=2)
            assert proc.returncode == 0 and b" tail " in rest and b"uic_absent" in rest
        finally:
            if proc.poll() is None:
                proc.kill()
    print("shutdown replay, immediate confirmation, profile rejection and late IRQ tail passed")

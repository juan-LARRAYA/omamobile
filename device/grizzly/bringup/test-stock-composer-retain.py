#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay a rescue, first B, repeated B and damaged consoles without a device."""
import os
import runpy
from pathlib import Path
import subprocess
import tempfile
import zlib

TAG = os.getenv("RETAIN_TEST_TAG", "a" * 32)
PREFIX = "[   37.100000][    T1] "
INV = "grizzly-stock-inventory: "
EXEC = "grizzly-composer-exec: "
BOOT = "grizzly-retain: boot " + TAG + " "


def console(lines):
    return "".join(PREFIX + row + "\n" for row in lines).encode()


def fixture_rows():
    source = "b" * 32
    rows = [BOOT + source, "private unrelated data", EXEC + "Binder profile intact"]
    for name in ("directory", "property_info", "properties_serial", "servicemanager_prop"):
        rows += [EXEC + f"properties pid1 {name} dev=2 ino=44 mode=0700 uid=0 gid=0",
                 EXEC + f"properties pid1 context {name}=u:object_r:properties_device:s0"]
    for pid, service in enumerate(("pixel.graphics.allocator-aidl", "vendor.hwcomposer-3"), 100):
        rows.append(f"init: ... started service '{service}' has pid {pid}")
        for event in ("prop_stat rc=0", "prop_dir dev=2 ino=44 mode=0700 uid=0 gid=0",
                      "prop_access rc=-1", "prop_contexts rc=0", "prop_init rc=-1",
                      "sm_wait_enter"):
            rows.append(EXEC + f"Binder tid={pid} mono=50.100000 {event}")
    return rows


def exercise(binary, collector):
    def run(data, expected):
        p = subprocess.run([binary], input=data, capture_output=True, timeout=10)
        assert p.returncode == expected, (expected, p.returncode, p.stderr[:100])
        if expected != 2:
            assert not p.stdout
        return p.stdout

    rescue = console([INV + x for x in (
        "stock Grizzly slot B verified", "NV read-only guard complete parents=5 targets=9",
        "NV restricted reader acknowledged completion speed=high-speed state=configured",
        "NV restricted reader closed, requesting warm return")])
    run(rescue, 0)
    for bad in (b"", rescue + rescue, rescue[:-10], rescue.replace(b"targets=9", b"targets=8"),
                rescue + b"\0", b"X" * (2 * 1024 * 1024 + 1), rescue + console([BOOT + "b"*32])):
        run(bad, 1)
    source = "b" * 32
    rows = fixture_rows()
    frame = [EXEC + item for item in (
        "frame client pid=101 tid=110 start=51.000001 end=51.000002 path=1",
        "frame mode tid=115 mode=51.000003 submit=51.000004 flags=1024 returned=51.000007 blobs=1 fences=1",
        "frame fence timeline=CRTC:32-Out_ctrl0 context=91 seqno=12 init=51.000006",
        "frame irq number=439 cpu=2 enter=51.000008 pending=51.000009 bits=1 signal=51.000010 exit=51.000011 ov=unknown p=AAAAG3IDCjLK8A8A8A8A",
        "frame ops0 prior=0 cut=0 Qi%08x000001" % 51000009,
        "frame ops1", "frame ops2",
        "frame end events=12 calls=1 reads=1 first=51.000009 bits=1 joined=1 vb=0,0,0/0,0,0 last=-00000000")]
    # Exercise the actual frame formatter against the relay allowlist.
    # Preserve the expected wire format above as an independent check.
    cases = runpy.run_path(str(Path(__file__).with_name("test-stock-composer-frame.py")))
    client, mode, done, irq = (cases[k] for k in ("START", "MODE", "RETURN", "IRQ"))

    def collect(events):
        text = subprocess.check_output([collector], input=cases["trace"](events),
                                       text=True, timeout=15)
        return [EXEC + line for line in text.splitlines()]

    assert collect(client + mode + done + irq) == frame
    # Fill all operation slots and verify their order and CRC across re-entry.
    writes = [(115, "grc_L: (vs_drm) arg=0x58000 val=0x1")] * 29
    full = collect(client + mode + writes + irq + done)
    assert "cut=0" in full[4] and full[6].count(" Ls") == 9
    rows += frame
    rows += [EXEC + f"{name} hits=1 written=1 reported=1 complete=1"
             for name in ("Binder", "BinderRetry")]
    first = console(rows)
    panel = collect(client + mode + cases["PANEL"] + cases["TIMEOUT"] + cases["overflow_irq"]() + done)
    assert " te=" in panel[0] and "joined=1" in panel[-1]
    packet = first.replace(console(frame), console(panel))
    te_relay = run(packet, 2)
    assert panel[0].encode() in te_relay
    te_copy = [line.removeprefix("<6>") for line in te_relay.decode().splitlines()]
    assert run(console([BOOT + "c"*32] + te_copy), 2) == te_relay
    run(packet.replace(b" te=", b" te=0"), 1)
    run(packet.replace(b" te=", b" te=x"), 1)
    idle_input = cases["idle_trace"](client + mode + [cases["IDLE_G"]] + done + irq)
    idle_output = subprocess.check_output([collector], input=idle_input, text=True, timeout=15)
    idle_rows = [EXEC + line for line in idle_output.splitlines()]
    assert idle_rows[-1].endswith(" idleG=1")
    packet = first.replace(console(frame), console(idle_rows))
    relay = run(packet, 2)
    assert relay.count(b" idleG=1\n") == 1
    copied = [line.removeprefix("<6>") for line in relay.decode().splitlines()]
    again = console([BOOT + "c"*32] + copied)
    assert run(again, 2) == relay
    run(again.replace(b"idleG=1", b"idleG=2"), 1)
    for count in (b"0", b"01", b"-1", b"14", b"131073", b"1 idleG=2", b"1 extra"):
        run(packet.replace(b"idleG=1", b"idleG=" + count), 1)
    # A rejected window is one row, never part of a successful summary.
    # Check every permitted token through the original and a second relay.
    reasons = ("stop-open stop-write cpu-open cpu-read cpu-range cpu-empty "
               "stats-open stats-read stats-duplicate stats-missing overrun commit-overrun dropped "
               "trace-open trace-read profile-open profile-read idle-format idle-active irq limit short-line lost header entries "
               "parse time hal event pending interrupt signal profile-te profile-line profile-duplicate "
               "profile-fields profile-miss profile-hits profile-missing").split()
    reasons += ["event-" + site for site in cases["SITES"]]
    fallback = EXEC + "frame unavailable"
    for reason in [""] + reasons:
        row = fallback + (" reason=" + reason if reason else "")
        result = run(first.replace(console(frame), console([row])), 2)
        assert result.count(row.encode() + b"\n") == 1
        copied = [line.removeprefix("<6>") for line in result.decode().splitlines()]
        again = console([BOOT + "c"*32] + copied)
        assert run(again, 2) == result
    for suffix in ("", "event-Y", "private", "time extra", "time reason=lost", "0x1234"):
        bad = console([fallback + " reason=" + suffix])
        run(first.replace(console(frame), bad), 1)
        run(first + bad, 1)
    run(first + console([fallback + " reason=lost"]), 1)
    run(first.replace(console(frame), console([fallback, fallback + " reason=time"])), 1)
    run(again.replace(b"reason=event-Z", b"reason=event-I"), 1)  # CRC mismatch
    for bad in (first.replace(console(frame), b""), first.replace(b"pid=101", b"pid=102"),
                first.replace(b"seqno=12", b"seqno=bad"), first.replace(console(frame), console(frame[::-1]))):
        run(bad, 1)
    for row in rows:
        if "servicemanager_prop" in row or row in frame:
            run(console([item for item in rows if item != row]), 1)
            run(console(rows + [row]), 1)
    ready = [row.replace("0700", "0711" if " directory " in row or " prop_dir " in row else "0444")
             .replace("prop_access rc=-1", "prop_access rc=0").replace("prop_init rc=-1", "prop_init rc=0")
             for row in rows]
    assert b"servicemanager_prop dev=2 ino=44 mode=0444" in run(console(ready), 2)
    result = run(first, 2)
    assert all(row.encode() in result for row in frame)
    assert b"private" not in result and result.count(b"prop_dir ") == 2
    lines = [line.removeprefix("<6>") for line in result.decode().splitlines()]
    assert lines[0] == "grizzly-retain: source " + source
    crc = zlib.crc32((source + "\0").encode())
    for i, line in enumerate(lines[1:-1]):
        start = f"grizzly-retain: row {i} "
        assert line.startswith(start)
        crc = zlib.crc32((line[len(start):] + "\0").encode(), crc)
    assert lines[-1] == f"grizzly-retain: end {len(lines)-2} {crc:08x}"
    repeat = console([BOOT + "c"*32] + lines)
    assert len(repeat) <= 8192 and run(repeat, 2) == result
    # Preserve an early signal, an earlier unrelated frame-start, and
    # a mismatched fence as distinct outcomes through two B re-entries.
    mismatch = [(tid, line.replace("seqno=12", "seqno=13")) for tid, line in irq]
    for events, expected in (
            (mode + irq + done, "joined=1"),
            (irq[:2] + irq[-1:] + mode + done + irq, "joined=1"),
            (mode + done + mismatch, "joined=0")):
        summary = collect(client + events)
        assert len(summary) == 8 and expected in summary[-1].split()
        relayed = run(first.replace(console(frame), console(summary)), 2)
        assert all(line.encode() in relayed for line in summary)
        again = [line.removeprefix("<6>") for line in relayed.decode().splitlines()]
        assert run(console([BOOT + "c"*32] + again), 2) == relayed
    both = collect(client + cases["vblank"](491, "W") + mode + cases["vblank"](115, "F")
                   + cases["vblank"](491, "W") + cases["overflow_irq"](0x80000001) + done)
    assert "ov=80000001@" in both[3] and "vb=0,1,0/1,1,0 last=W" in both[-1]
    packet = first.replace(console(frame), console(both))
    relay = run(packet, 2)
    assert all(row.encode() in relay for row in both)
    copied = [line.removeprefix("<6>") for line in relay.decode().splitlines()]
    assert run(console([BOOT + "c"*32] + copied), 2) == relay
    run(packet.replace(b"ov=80000001@", b"ov=8000000@"), 1)
    run(packet.replace(b"last=W", b"last=Z"), 1)
    packed = first.replace(console(frame), console(full))
    relay = run(packed, 2)
    assert all(row.encode() in relay for row in full)
    copied = [line.removeprefix("<6>") for line in relay.decode().splitlines()]
    assert run(console([BOOT + "c"*32] + copied), 2) == relay
    run(packed.replace(b" Ls", b" Zs", 1), 1)
    run(packed.replace(b"frame ops1", b"frame ops0", 1), 1)
    for bad in (first.replace(TAG.encode(), b"d"*32), console(rows[:-1]),
                console(rows + [rows[-1]]), console(rows + [rows[0]]),
                first.replace(b"prop_dir ", b"prop_dir bad "),
                first.replace(b"mode=0700", b"mode=0700 private"),
                repeat.replace(b"mode=0700", b"mode=0711"), repeat[:-6],
                repeat.replace(b"row 0 ", b"row 9 "), repeat + console(lines),
                console([BOOT + source]), console(rows + [rows[-3]]*60)):
        run(bad, 1)
    print("Rescue, property relay, identity, CRC, repeated boots and rejection cases passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        binary = os.getenv("RETAIN_TEST_BINARY")
        if not binary:
            binary = Path(tmp) / "retain"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-DRETAIN_REPLAY", "-DFRAME_CAPTURE",
                            f'-DRETAIN_TRIAL="{TAG}"', Path(__file__).with_name("stock-composer-retain.c"),
                            "-o", binary], check=True)
        collector = os.getenv("FRAME_TEST_BINARY")
        if not collector:
            collector = Path(tmp) / "frame"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-DFRAME_REPLAY",
                            Path(__file__).with_name("stock-composer-frame.c"),
                            "-o", collector], check=True)
        exercise(binary, collector)

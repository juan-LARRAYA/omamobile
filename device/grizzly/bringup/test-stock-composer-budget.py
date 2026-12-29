#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check bounded TE detail separately from the complete retention budget."""
import os
import re
import runpy
import subprocess
import tempfile
from pathlib import Path

BUDGET = 7680
FRAME = runpy.run_path(str(Path(__file__).with_name("test-stock-composer-frame.py")))
TE = re.compile(r"[A-Za-z0-9_-]{40}")
TOKEN = re.compile(r" [ECHLDBSPAMNORTXQFWV][six][0-9a-f]{13}[01]")
MAX_INT = 2**31 - 1
MAX_U64 = 2**64 - 1
SHORT = (115, 2)
CLOSE = ("finish", "drop", "done", "put", "put_end")


def rows(items, tid=MAX_INT, cpu=127):
    return [(tid, cpu, data) for _, data in items]


def packet(items, tgid, second=119):
    """Same record format as trace(), but at the widest legal field widths."""
    return FRAME["PROFILE"].replace("gte_compare 40", "gte_compare 300") + \
        f"# entries-in-buffer/entries-written: {len(items)}/{len(items)}\n" + "".join(
            f"worker-{tid} ( {tgid}) [{cpu:03d}] d.... {second}.{i:06d}: {data}\n"
            for i, (tid, cpu, data) in enumerate(items))


def run(binary, items, tgid=MAX_INT):
    p = subprocess.run([binary], input=packet(items, tgid), text=True,
                       capture_output=True, timeout=30)
    assert p.returncode == 0, (p.returncode, p.stderr, p.stdout[-400:])
    assert not p.stderr
    assert p.stdout.endswith("\n")
    lines = p.stdout.splitlines()
    # No partial tail: every emitted byte belongs to one terminated row.
    assert len(p.stdout) == sum(len(line) + 1 for line in lines)
    return lines


def cost(lines):
    return sum(len(line) + 80 for line in lines)


def enable(tid=MAX_INT):
    return FRAME["te"]("enable", 0x80004, 0x6000000, 1, 0, 0, tid=tid)[1]


def close(tid=MAX_INT):
    return [FRAME["te"](name, *((0,) if name in ("finish", "drop") else ()), tid=tid)[1]
            for name in CLOSE]


def exercise(binary):
    def decode(field):
        return runpy.run_path(str(Path(__file__).with_name(
            "decode-stock-composer-te.py")))["decode"](field)

    def inspect(lines, expect_details, clipped, tokens=10):
        assert lines[-1] == "PH on=0 pre=0 post=0 lost=0/0"
        assert lines[-3].startswith("FS path=unknown ") and " signal " in lines[-2]
        lines = lines[:-3]
        assert len(lines) == expect_details + 8, (len(lines), expect_details)
        assert [line.split()[1] for line in lines[:8]] == [
            "client", "mode", "fence", "irq", "ops0", "ops1", "ops2", "end"]
        assert all(line.startswith("TE ") for line in lines[8:])
        assert len(lines[8:]) == expect_details
        assert not any("\n" in line or "\r" in line for line in lines)
        assert max(map(len, lines)) <= 232
        assert max(map(len, lines[8:] or [0])) <= 79
        client, mode, fence, irq, *ops, end = lines[:8]
        field = client.split(" te=")[1]
        assert TE.fullmatch(field) or field == "limit", field
        if field != "limit":
            assert bool(decode(field)["flags"] & 128) == clipped
        assert "path=1" in client
        assert "flags=4294967039" in mode and "blobs=1 fences=1" in mode
        assert "context=18446744073709551615 seqno=18446744073709551615" in fence
        assert "number=439 cpu=127" in irq and "bits=1" in irq
        assert "ov=ffffffff@" in irq
        if tokens:
            assert sum(len(TOKEN.findall(line)) for line in ops) == tokens
        assert "joined=1" in end and "vb=0,0,0/0,0,0" in end
        assert "last=-00000000" in end
        # Row shape, with values removed, must not depend on TE detail.
        return tuple(tuple(word.split("=")[0] for word in line.split() if "=" in word)
                     for line in (client, mode, fence, irq, *ops, end))

    fence = ("driver=vs-drm timeline=CRTC:2147483647-Out_ctrl0 "
             f"context={MAX_U64} seqno={MAX_U64}")
    mode = [(115, "mode: (hal) id=4294967295"),
            (115, "submit: (hal) flags=0xfffffeff"),
            (115, "grc_mode: (drm) blob=0x100"),
            (115, "dma_fence_init: " + fence)]
    irq = [FRAME["IRQ"][0], FRAME["overflow_irq"]()[1], FRAME["overflow_irq"]()[2],
           FRAME["overflow_irq"]()[3],
           (0, "grc_Z: (vs_drm) word=0xffffffff status=0x1 offset=0x80014 "
               "one=0x0 two=0x0"),
           (0, "dma_fence_signaled: " + fence), FRAME["IRQ"][-1]]

    def frame(details, extra=()):
        return (rows(FRAME["START"]) + rows(mode) + list(details) +
                list(extra) + rows(irq) + rows(FRAME["RETURN"]))

    def ops(count):
        return [(MAX_INT, 127, "grc_L: (vs_drm) arg=0xfffff val=0x1")
                for _ in range(count)]

    # 1. Maximum supplemental rows, short values, exactly at the 32-row cap.
    short = [data for _, data in FRAME["PANEL"]] + [enable(SHORT[0])] * 31
    short.append(FRAME["te"]("compare", 1, 1, tid=SHORT[0])[1])
    short += [data for _, data in FRAME["TIMEOUT"][1:]]
    short = [(SHORT[0], SHORT[1], data) for data in short]
    short_lines = run(binary, frame(short))
    assert sum(line.startswith("TE ") for line in short_lines) == 32
    short_shape = inspect(short_lines, 32, True, 2)

    # 2. Maximum rows at full 64-bit widths: highest TID and CPU, longest
    #    timestamp, ULLONG fence fields and both hex fields saturated.
    wide = [(MAX_INT, 127, data)
            for _, data in FRAME["PANEL"][:4] + [FRAME["te"]("base", MAX_U64, MAX_U64,
                                                            tid=MAX_INT)]]
    wide += [(MAX_INT, 127, enable()) for _ in range(31)]
    wide.append((MAX_INT, 127,
                 FRAME["te"]("compare", MAX_U64, MAX_U64, tid=MAX_INT)[1]))
    wide += [(MAX_INT, 127, data) for data in close()]
    wide_lines = run(binary, frame(wide))
    wide_shape = inspect(wide_lines, 32, True, 2)
    assert "base ffffffffffffffff ffffffffffffffff" in wide_lines[12]
    assert "enable 80004 6000000" in wide_lines[13]
    assert wide_shape == short_shape

    # 3. Mixed: clipped detail and 30 window samples (28 synthetic writes
    #    plus the IRQ Q/A pair) at their widest token, so the independent
    #    ops clipping still reports cut=0.
    mixed = wide[:-5] + ops(28) + wide[-5:]
    mixed_lines = run(binary, frame(mixed))
    assert inspect(mixed_lines, 32, True, 30) == short_shape
    assert any("cut=0" in line for line in mixed_lines)

    # 4. A summary count that no longer fits one byte is exactly te=limit.
    limit = [(MAX_INT, 127, data)
             for _, data in FRAME["PANEL"][:4] + [FRAME["te"]("base", MAX_U64, MAX_U64,
                                                          tid=MAX_INT)]]
    limit += [(MAX_INT, 127,
               FRAME["te"]("compare", MAX_U64, MAX_U64, tid=MAX_INT)[1])] * 255
    limit += ops(28)
    limit += [(MAX_INT, 127, data) for data in close()]
    limit_lines = run(binary, frame(limit))
    assert inspect(limit_lines, 9, False, 30) == short_shape
    assert limit_lines[0].endswith(" te=limit")

    # TE detail is direct console output only. Exercise a complete record,
    # including the prefixes, service metadata and profiles charged by retain.c.
    # Pre-on rolls, post-on freezes. A second on must not restart either.
    lead = rows([FRAME["te"]("pm_got", i) for i in range(18)])
    later = rows([FRAME["te"]("ph_state", i) for i in range(34)])
    on = rows([FRAME["te"]("on")])
    sends = rows([FRAME["te"]("fs_flags", 0xffffffff), FRAME["te"]("fs_skip", 1)] * 32)
    full = run(binary, frame(lead + on + later + on + mixed + sends))
    assert full[40].endswith("total=65 cut=1") and "path=unknown " in full[40]
    assert all(line.startswith("FS ") for line in full[41:105])
    detail = full[40:105]
    full = full[:40] + full[105:]
    assert full[40] == "PH on=1 pre=18 post=34 lost=2/2"
    assert len(full) == 41 + 48
    for i, line in enumerate(full[41:], 2):
        assert line.startswith(f"PH {i} us=")
        assert line.endswith(f" pm_got {i:x}" if i < 18 else f" ph_state {i-18:x}")
    assert "joined=1" in full[7]
    # Equal timestamps for both TE waits, including the on delimiters.
    padding = rows([FRAME["te"]("on_end")])
    neutral = rows([FRAME["te"]("fs_tail"), FRAME["te"]("fs_arm")] * 32)
    control = run(binary, frame(padding * 18 + on + rows([FRAME["te"]("flush")]) * 34 +
                                on + mixed + neutral))
    assert full[:8] == control[:8]
    return full[:40] + detail + full[40:]


def boundary(validator, lines, relay):
    prefix = relay["EXEC"]
    console = relay["console"]
    initial = relay["fixture_rows"]()
    base = initial[2:] + [prefix + line.replace("pid=2147483647", "pid=101")
                          for line in lines[:8]]
    base += [prefix + f"{name} hits=1 written=1 reported=1 complete=1"
             for name in ("Binder", "BinderRetry")]
    short = base.copy()
    detail = [prefix + line for line in lines[8:]]
    extra = prefix + "Binder tid=101 mono=50.100000 sm_wait_done"
    while cost(base + [extra]) <= BUDGET:
        base.append(extra)
    # Grow allowed inode fields to hit the exact limit, without extra rows.
    def fill(target):
        result = list(base)
        for i, line in enumerate(result):
            n = min(16, target - cost(result))
            if n > 0 and " ino=44 " in line:
                result[i] = line.replace(" ino=44 ", " ino=44" + "0"*n + " ")
        assert cost(result) == target and len(result) <= 48, (cost(result), target, len(result))
        return result

    def replay(rows, status):
        p = subprocess.run([validator], input=console(rows), capture_output=True)
        assert p.returncode == status, (status, p.returncode, p.stderr)
        return p.stdout

    assert max(map(len, lines[8:])) < 136  # include the terminating NUL
    # Exercise the actual per-row cap separately from the total budget.
    # Zero-pad prior within its 20-digit grammar on the full ops row.
    index = next(i for i, line in enumerate(short) if "frame ops0 prior=0 " in line)
    for size, status in ((232, 2), (233, 1)):
        rows = short.copy()
        width = 1 + size - len(rows[index])
        assert 1 <= width <= 20
        rows[index] = rows[index].replace("prior=0 ", "prior=" + "0" * width + " ")
        assert len(rows[index]) == size and cost(rows) <= BUDGET
        replay(initial[:1] + rows, status)
    for size in (7655, 7678, 7680):
        rows = fill(size)
        assert max(map(len, rows)) <= 232
        output = replay(initial[:1] + rows + detail, 2)
        assert output == replay(initial[:1] + rows, 2)
        copy = [line.removeprefix("<6>") for line in output.decode().splitlines()]
        assert [line.split(" ", 3)[3] for line in copy[1:-1]] == rows
        assert replay([relay["BOOT"] + "c"*32] + copy, 2) == output
    assert not replay(initial[:1] + fill(7681), 1)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        binary = os.getenv("FRAME_BUDGET_BINARY")
        if not binary:
            binary = Path(tmp) / "frame"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-DFRAME_REPLAY",
                            "-DFRAME_DETAIL",
                            Path(__file__).with_name("stock-composer-frame.c"),
                            "-o", binary], check=True)
        relay = runpy.run_path(str(Path(__file__).with_name("test-stock-composer-retain.py")))
        validator = Path(tmp) / "retain"
        subprocess.run(["cc", "-DRETAIN_REPLAY", "-DFRAME_CAPTURE",
                        '-DRETAIN_TRIAL="' + relay["TAG"] + '"',
                        Path(__file__).with_name("stock-composer-retain.c"),
                        "-o", validator], check=True)
        boundary(validator, exercise(binary), relay)
        print("Full relay passed at 7655, 7678 and 7680 bytes, rejected at 7681")

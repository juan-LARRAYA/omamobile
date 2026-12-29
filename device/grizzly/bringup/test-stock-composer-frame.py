#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay D1 worker, modeset, frame-start and out-fence evidence without hardware."""
import base64
import os
import re
import runpy
from pathlib import Path
import subprocess
import tempfile

PROFILE = "overrun: 0\ncommit overrun: 0\ndropped events: 0\ngrc_pending 2 0\ngrc_mode 3 0\n--\n"
SITES = "ECHLDBSPAMNORTXFWGVIZ"
PROFILE = PROFILE.replace("--", "".join(f"grc_{code} 40 0\n" for code in SITES) + "--")
TE = [row.split()[0] for row in Path(__file__).with_name("stock-composer-frame.sh").read_text()
      .split("stock_te_sites='")[1].split("'")[0].splitlines() if row.strip()]
PROFILE = PROFILE.replace("--", "".join(f"gte_{code} 40 0\n" for code in TE) + "--")
FENCE = "driver=vs-drm timeline=CRTC:32-Out_ctrl0 context=91 seqno=12"
START = [(101, "hal_init: (hal)"), (110, "client_create: (hal)"), (110, "client_ok: (hal)")]
MODE = [(115, "mode: (hal) id=75"), (115, "submit: (hal) flags=0x400"),
        (115, "grc_mode: (drm) blob=0x100"), (115, "dma_fence_init: " + FENCE)]
RETURN = [(115, "returned: (hal) rc=0")]
IRQ = [(0, "irq_handler_entry: irq=439 name=f600000.dc9x00:dpu_be@80000"),
       (0, "grc_pending: (vs_drm) value=0x1 bank=0x80008"), (0, "dma_fence_signaled: " + FENCE),
       (0, "irq_handler_exit: irq=439 ret=handled")]


def vblank(tid, path):
    return [(tid, f"grc_{path}: (vs_drm)"),
            (tid, "grc_V: (vs_drm) arg=0xb6000 val=0x1"),
            (tid, "grc_G: (vs_drm)")]


def overflow_irq(word=0):
    return [IRQ[0], (0, "grc_I: (vs_drm)"), IRQ[1],
            (0, "grc_A: (vs_drm) arg=0x80008 val=0x1"),
            (0, f"grc_Z: (vs_drm) word={word:#x} status=0x1 offset=0x80014 one=0x0 two=0x0"),
            *IRQ[2:]]


def trace(rows):
    return PROFILE + f"# entries-in-buffer/entries-written: {len(rows)}/{len(rows)}\n" + "".join(
        f"worker-{tid} ( {101 if tid else 0}) [002] d.... 51.{i:06d}: {data}\n"
        for i, (tid, data) in enumerate(rows))


IDLE_G = (0, "grc_G: (vs_drm)")
IDLE_PREFIX = "          <idle>-0       (-------)"


def idle_trace(rows):
    return trace(rows).replace("worker-0 ( 0)", IDLE_PREFIX)


def te(name, *values, tid=115):
    return tid, f"gte_{name}: (probe)" + "".join(
        f" {k}={v:#x}" for k, v in zip("abcde", values))


PANEL = [te("panel"), te("outer", 0), te("wait"), te("inner", 0, 0), te("base", 1, 1)]
TIMEOUT = [te("compare", 1, 1), te("finish", 0), te("drop", 0),
           te("done"), te("put"), te("put_end")]


def exercise_te(run, rejection):
    def packet(events):
        return trace(START + MODE + events + overflow_irq() + RETURN)

    def decode(events):
        out = run(packet(events))
        assert "joined=1" in out and "ov=00000000@" in out
        return out.splitlines()[0].split(" te=")[1]

    unpack = runpy.run_path(str(Path(__file__).with_name("decode-stock-composer-te.py")))["decode"]
    silent = PANEL + TIMEOUT
    assert unpack(decode(silent))["result"] == "timeout"
    # Exercise both setup paths and PM callbacks during a silent wait.
    # Neither a helper return nor resume is a TE event.
    resume = [te("pm_begin", tid=230), te("pm_iso", tid=230), te("pm_end", 0, tid=230)]
    cold = [te("pm_vote", 0), te("pm_get"), *resume, te("pm_got", 0),
            te("on"), te("on_end"), te("ph_pre", 0), te("ph_prepare"),
            te("ph_power"), te("ph_power_ret", 0), te("ph_reset"), te("ph_reset_end"),
            te("ph_prepared"), te("ph_pre_end"), te("ph_bridge", 0),
            te("ph_enable"), te("ph_state", 0), te("ph_helper"), te("ph_init", 0)]
    handoff = [te("pm_vote", 1), te("on"), te("on_end"), te("ph_pre", 1),
               te("ph_pre_end"), te("ph_bridge", 2), te("ph_init", 0), te("ph_result", 0),
               te("ph_change", 0), te("ph_disabled"), te("ph_enable"), te("ph_state", 6),
               te("ph_helper"), te("ph_init", 1), te("ph_fast")]
    for path in (cold, handoff):
        events = path + [te("ph_result", 0), te("ph_return", 0), te("ph_gate", 3)]
        events += PANEL[:1] + [te("pm_active", 1)] + PANEL[1:] + resume + TIMEOUT
        assert unpack(decode(events))["result"] == "timeout"
    bad = packet(cold + silent)
    rejection(bad.replace("gte_ph_pre 40 0", "gte_ph_pre 40 1"), "profile-te")
    rejection(bad.replace("gte_pm_begin 40 0\n", ""), "profile-missing")
    rejection(bad.replace("gte_ph_pre: (probe) a=0x0", "gte_ph_pre: (probe) a=(fault)"), "event")
    assert unpack(decode([te("panel"), te("outer", 1)]))["result"] == "panel-get-error"
    for broken in ("A"*40, decode(silent)[:-1], decode(silent)+"A"):
        try:
            unpack(broken)
        except ValueError:
            continue
        raise AssertionError("invalid TE packet accepted")
    code = base64.urlsafe_b64decode(decode(silent))
    assert len(code) == 30 and code[12:] == bytes([1, 0, 2] + [0]*14 + [1])
    assert base64.urlsafe_b64decode(decode([te("panel"), te("outer", 1)]))[12] == 4
    assert base64.urlsafe_b64decode(decode(PANEL[:3] + [te("inner", 0, 1)] + TIMEOUT[3:]))[12] == 5
    fast = PANEL[:-1] + [te("base", 1, 2)] + TIMEOUT[2:]
    assert base64.urlsafe_b64decode(decode(fast))[12] == 3
    read = [(0, "grc_pending: (vs_drm) value=0x6000000 bank=0x80008"),
            (0, "grc_A: (vs_drm) arg=0x80008 val=0x6000000")]
    irq = [IRQ[0], (0, "grc_I: (vs_drm)"), *read, te("be", tid=0),
           te("rise", 0, 1, 1, tid=0), te("select_r", 1, tid=0),
           te("call_r", 0, tid=0), te("update", 0, tid=0),
           te("add", 0, 1, tid=0), te("wake", 0, tid=0),
           te("ret_r", 1, tid=0), IRQ[-1]]
    def stream(events):
        return packet(events).replace("grc_pending 2 0", "grc_pending 4 0")

    def counts(events):
        result = run(stream(events))
        assert "joined=1" in result
        field = result.splitlines()[0].split(" te=")[1]
        assert unpack(field)["result"] in ("timeout", "queued-change")
        return base64.urlsafe_b64decode(field)[12:]

    changed = [te("compare", 1, 2), te("finish", 1)] + TIMEOUT[2:]
    assert counts(PANEL + irq + changed) == bytes([2,0,2,1,1,0,3,0,1,1,0,1,1,1,1,0,0,1])
    assert counts(PANEL + [te("check"), te("read")] + read + TIMEOUT)[3:8] == bytes([1,0,1,0,3])
    assert counts(PANEL + TIMEOUT[:1] + irq + TIMEOUT[1:]) == code[12:]
    assert counts(PANEL + irq[:8] + [te("ret_r", 0, tid=0), IRQ[-1]] + TIMEOUT)[11:15] == bytes([1,0,0,0])
    assert counts(PANEL + irq[:9] + irq[10:] + TIMEOUT)[11:15] == bytes([1,1,0,1])
    assert counts(PANEL + [te("enable", 0x80004, 0x6000000, 1, 0, 0),
                           te("clear", 0x80008, 0x2000000)] + TIMEOUT)[15:17] == bytes([1,1])
    for events in [PANEL, PANEL + silent, PANEL + read[:1] + TIMEOUT,
                   PANEL + [te("compare", 2, 1)] + TIMEOUT,
                   PANEL + [te("call_f", 0), te("ret_r", 0)] + TIMEOUT,
                   PANEL + [te("clear", 0x80008, 1)] + TIMEOUT,
                   PANEL + [te("call_f", 0)] + TIMEOUT]:
        assert decode(events) == "invalid"
    # A different BE leaf can
    # still enter the common handler and advance the panel wait.
    outside = [(0, "grc_I: (vs_drm)"),
               (0, "grc_pending: (vs_drm) value=0x2000000 bank=0x80008"),
               (0, "grc_A: (vs_drm) arg=0x80008 val=0x2000000"),
               te("be", tid=0), te("rise", 0, 1, 1, tid=0),
               te("select_r", 1, tid=0), te("call_r", 0, tid=0),
               te("update", 0, tid=0), te("add", 0, 1, tid=0),
               te("wake", 0, tid=0), te("ret_r", 1, tid=0)]

    def outside_result(tail):
        return run(idle_trace(START + MODE + PANEL + outside + changed + tail + RETURN))

    # Matching outside signals are observable without opening the join.
    unpack_irq = runpy.run_path(str(Path(__file__).with_name("check-te-decision.py")))["unpack_irq"]

    def token(report):
        return unpack_irq(report.splitlines()[3])[0]

    def progress(report):
        return unpack_irq(report.splitlines()[3])[1]

    match = outside_result([IRQ[2]])
    other = outside_result([(0, IRQ[2][1].replace("seqno=12", "seqno=13"))])
    assert token(match).startswith("0000100001") and token(other) == "000010000000000000"
    for irq_id, code in [(440, "3"), (441, "4"), (442, "5")]:
        entry, leave = [(tid, line.replace("439", str(irq_id))) for tid, line in (IRQ[0], IRQ[-1])]
        bracket = [entry] + outside + [IRQ[2], leave]
        data = idle_trace(START + MODE + PANEL + bracket + changed + RETURN)
        observed = run(data)
        half = f"{irq_id:04x}{int(code)+8:x}"
        assert token(observed).startswith(half + half) and "joined=0" in observed
        split = run(idle_trace(START + MODE + PANEL + [entry] + outside +
                               [leave] + changed + RETURN + [entry, IRQ[2], leave]))
        assert token(split).startswith(f"{half}{irq_id:04x}{code}") and "joined=0" in split
        for bad in ([entry] + bracket, bracket[:-1], bracket[:-1] + [IRQ[-1]],
                    bracket + [IRQ[2]]):
            run(idle_trace(START + MODE + PANEL + bad + changed + RETURN), 1)
    for report in (match, outside_result([])):
        assert "calls=0 reads=1" in report and "joined=0" in report and "cut=1" in report
        assert "signal=0.000000" in report
        obs = unpack(report.splitlines()[0].split(" te=")[1])
        assert obs["result"] == "queued-change" and obs["outside_te_mask"] == 1
        assert obs["irq_reads"] == 0 and obs["count_adds"] == obs["wakes"] == 1
    # A subsequent independent, qualified frame IRQ still joins.
    later = outside_result(overflow_irq())
    assert "calls=1 reads=2" in later and "joined=1" in later and "cut=0" in later

    # v101 separates the late read from entry. Move only the latter across the
    # final comparison, keeping the later read, ACK and joined fence fixed.
    def around_expiry(placement, leaf=440):
        entry, leave = [(tid, line.replace("439", str(leaf)))
                        for tid, line in (IRQ[0], IRQ[-1])]
        handler = [(0, "grc_I: (vs_drm)"), *read, te("be", tid=0), leave]
        arm = [te("enable", 0x80004, 0x6000007, 1, 0, 0),
               *vblank(115, "F"), te("clear", 0x80008, 0x2000000)]
        events = PANEL[:1] + arm + PANEL[1:]
        events += ([entry] + handler + TIMEOUT if placement == "inside" else
                   TIMEOUT[:1] + [entry] + handler + TIMEOUT[1:])
        events += [te("enable", 0x80004, 0x6000007, 1, 0, 0)]
        # The waiter runs on CPU 2. A handler on CPU 3 may span its compare.
        lines = stream(events).splitlines(keepends=True)
        start = next(i for i, line in enumerate(lines) if "irq_handler_entry:" in line)
        for i in range(start, start + 1 + len(handler)):
            lines[i] = lines[i].replace("[002]", "[003]")
        # Make room on the mono clock without changing any other time.
        lines = [re.sub(r"51\.(\d{6}):", lambda m: f"51.{int(m[1])*10:06d}:", line)
                 for line in lines]
        if placement in ("before", "tie"):
            stamp = int(re.search(r"51\.(\d{6}):", lines[start-1])[1])
            delta = 0 if placement == "tie" else 1
            lines[start] = re.sub(r"51\.\d{6}:", f"51.{stamp-delta:06d}:", lines[start])
            lines[start-1], lines[start] = lines[start], lines[start-1]
        elif isinstance(placement, int):
            # Put the final comparison between adjacent handler steps.
            compare = lines.pop(start-1)
            index = start-1 + placement
            stamp = int(re.search(r"51\.(\d{6}):", lines[index])[1])
            lines.insert(index, re.sub(r"51\.\d{6}:", f"51.{stamp-1:06d}:", compare))
        return run("".join(lines))

    after = around_expiry("after")
    before = around_expiry("before")
    falling = around_expiry("after", 441)
    # The entire v100 evidence set is still identical.
    assert after.split(" p=")[0] == before.split(" p=")[0] == falling.split(" p=")[0]
    assert token(after) == token(before) == token(falling)
    assert progress(before)["wait"]["open"] == dict(route="rising", stage="entry")
    assert progress(before)["wait"]["entries"] == ["rising"]
    assert progress(after)["wait"]["entries"] == []
    assert progress(after)["after_until_enable"]["entries"] == ["rising"]
    assert progress(falling)["after_until_enable"]["entries"] == ["falling"]
    assert "joined=1" in after and token(after).startswith("0000001b72")
    assert unpack(after.splitlines()[0].split(" te=")[1])["reads"] == 0
    assert progress(around_expiry("tie"))["wait"]["tied"]
    for i, stage in enumerate(("entry", "helper", "read", "ack", "dispatch"), 1):
        phased = progress(around_expiry(i))
        assert phased["wait"]["open"] == dict(route="rising", stage=stage)
        assert not phased["wait"]["tied"] and not phased["after_until_enable"]["open"]
    early = around_expiry("inside")
    assert token(early).startswith("01b8b01b72") and "joined=1" in early
    assert unpack(early.splitlines()[0].split(" te=")[1])["reads"] == 1

    # A sampled zero is observable even when no TE-bearing read is retained.
    zero = [(0, "grc_pending: (vs_drm) value=0x0 bank=0x80008")]
    sampled = run(stream(PANEL + zero + TIMEOUT))
    row = unpack(sampled.splitlines()[0].split(" te=")[1])
    assert row["reads"] == 1 and row["first_te_read_us"] == 0
    assert token(sampled).startswith("0000001b72") and "joined=1" in sampled

    def leaf(n):
        return [(tid, line.replace("439", str(n))) for tid, line in (IRQ[0], IRQ[-1])]

    clear = [te("clear", 0x80008, 0x2000000)]
    rearm = [te("enable", 0x80004, 0x6000007, 1, 0, 0)]
    # The observed enable / direct START / rising clear sequence can precede
    # either outcome. Vary prior suspend independently of later delivery.
    arm = rearm + vblank(115, "F") + clear
    disable = [te("enable", 0x80004, 7, 0, 0, 0)]
    for prior in ([], [te("reset")]):
        setup = prior + PANEL[:1] + arm + PANEL[1:]
        for delivered in (False, True):
            wait = [leaf(440)[0], *outside, leaf(440)[1], *changed] if delivered else TIMEOUT
            report = run(stream(setup + wait + disable + arm))
            summary = unpack(report.splitlines()[0].split(" te=")[1])
            assert summary["flags"] == (5 if prior else 1)
            assert summary["result"] == ("queued-change" if delivered else "timeout")
            assert summary["reads"] == summary["count_adds"] == int(delivered)
            assert summary["clears"] == summary["enables"] == 0
            phases = progress(report)
            assert phases["wait"]["entries"] == (["rising"] if delivered else [])
            assert all(item["open"] is None for item in phases.values())
            assert "joined=1" in report and "vb=0,0,0/2,0,0" in report
    # A reset inside the wait carries a separate warning from pre-arm history.
    assert unpack(decode(PANEL + [te("reset")] + TIMEOUT))["flags"] & 16

    series = PANEL[:1] + leaf(440)*2 + clear + leaf(441) + PANEL[1:]
    series += leaf(442) + TIMEOUT[:1] + leaf(440) + TIMEOUT + leaf(441) + rearm
    phases = progress(run(packet(series)))
    assert phases["panel_to_clear"]["entries"] == ["rising"]
    assert phases["panel_to_clear"]["repeated"]
    assert phases["clear_to_base"]["entries"] == ["falling"]
    assert phases["wait"]["entries"] == ["rising", "other"]
    assert phases["after_until_enable"]["entries"] == ["falling"]
    assert not phases["after_until_enable"]["repeated"]
    # A subsequent output enable and its clear cannot rewrite the first wait.
    assert progress(run(packet(series + leaf(442) + clear + rearm))) == phases
    assert progress(run(packet(silent)))["panel_to_clear"] == {"unavailable": "missing"}
    # Two distinct CPUs inside handlers at the cutoff must not be reduced
    # to either one, nor conflated with no active handler.
    pair = [leaf(440)[0], leaf(441)[0], *TIMEOUT[:1], leaf(441)[1], leaf(440)[1]]
    lines = packet(PANEL + pair + TIMEOUT[1:] + rearm).splitlines(keepends=True)
    for i, line in enumerate(lines):
        for irq_id, cpu in ((440, 3), (441, 4)):
            if f"irq={irq_id} " in line:
                lines[i] = line.replace("[002]", f"[{cpu:03d}]")
    concurrent = progress(run("".join(lines)))["wait"]
    assert concurrent["entries"] == ["rising", "falling"] and concurrent["overlap"]
    assert concurrent["open"] == {"unavailable": "multiple"}

    broken = [leaf(440)[0], (0, "grc_I: (vs_drm)"), (0, "grc_I: (vs_drm)"), leaf(440)[1]]
    assert progress(run(packet(PANEL + broken + TIMEOUT)))["wait"] == {"unavailable": "invalid"}

    raw = packet(silent)
    for bad in ["gte_base 0 0", "gte_base 1 1", "gte_base 1 0\ngte_base 1 0"]:
        rejection(raw.replace("gte_base 40 0", bad), "profile-te")
    rejection(raw.replace("gte_wait 40 0\n", ""), "profile-missing")
    large = packet(PANEL + TIMEOUT[:1]*255 + TIMEOUT[1:]).replace("gte_compare 40", "gte_compare 255")
    assert " te=limit" in run(large)


def exercise(binary):
    def run(data, expected=0):
        p = subprocess.run([binary], input=data, text=True, capture_output=True, timeout=15)
        assert p.returncode == expected, (p.returncode, p.stderr, data)
        if expected:
            assert not p.stdout
        return p.stdout

    raw = trace(START + MODE + RETURN + IRQ)
    result = run(raw)
    assert "path=1" in result and "joined=1" in result and len(result.splitlines()) == 8
    assert "context=91 seqno=12" in result and "0x100" not in result
    blocking = trace(START + MODE + IRQ + RETURN)
    assert "joined=1" in run(blocking)
    # v94 sampled both TE bits alongside frame-start before ioctl return.
    mixed = run(blocking.replace("value=0x1", "value=0x06000001"))
    assert "bits=100663297 joined=1" in mixed
    for status in ("0x06000000", "0x06000002"):
        assert "joined=0" in run(blocking.replace("value=0x1", "value=" + status))
    for before, after in (("flags=0x400", "flags=0x500"), ("rc=0", "rc=-22"),
                          ("id=75", "id=0"), ("value=0x1", "value=0x2"),
                          ("flags=0x400", "flags=0x0")):
        assert "joined=0" in run(raw.replace(before, after))
    for before, after in (("seqno=12", "seqno=13"), ("context=91", "context=92"),
                          ("CRTC:32", "CRTC:33"), ("Out_ctrl0", "Out_ctrl1")):
        assert "joined=0" in run(raw.replace(before, after, 1))
    assert "joined=0" in run(trace(START + MODE + MODE[-1:] + RETURN + IRQ))
    assert "joined=0" in run(trace(START + MODE + RETURN + IRQ[:1] + IRQ[2:]))
    run(trace(START + MODE + RETURN + IRQ[:-1]), 1)
    assert "joined=0" in run(trace(START + MODE + RETURN + MODE + RETURN + IRQ).replace("seqno=12", "seqno=2", 1))
    # Two distinct IRQs can share the same printed microsecond. The
    # handled exit from the second must never close the first signal.
    tied = trace(START + MODE + RETURN + IRQ + IRQ[:1] + IRQ[-1:])
    for i in range(9, 14):
        tied = tied.replace(f"51.{i:06d}", "51.000008")
    run(tied.replace("ret=handled", "ret=unhandled", 1), 1)
    assert "joined=1" in run(tied)

    # Select by submission order even when two workers return out of
    # order. A successful earlier call wins even if its fence is absent.
    earlier = [(121, data.replace("seqno=12", "seqno=11")) for _, data in MODE]
    overlap = trace(START + earlier + MODE + RETURN + [(121, RETURN[0][1])] + IRQ)
    for i in range(5, 9):
        overlap = overlap.replace(f"51.{i:06d}", "51.000004")
    prior = run(overlap)
    assert "mode tid=121" in prior and "seqno=11" in prior and "joined=0" in prior
    earlier_signal = "signaled: " + FENCE.replace("seqno=12", "seqno=11")
    assert "joined=1" in run(overlap.replace("signaled: " + FENCE, earlier_signal))
    failed = trace(START + earlier + MODE + RETURN + [(121, "returned: (hal) rc=-22")] + IRQ)
    assert "joined=1" in run(failed)
    assert "joined=0" in run(trace(START + earlier + MODE + RETURN + IRQ))

    # A fence match alone cannot establish client success or the
    # earliest observed frame-start. Preserve those distinctions.
    prior_irq = run(trace(START + IRQ[:2] + IRQ[-1:] + MODE + RETURN + IRQ))
    assert "first=51.000004" in prior_irq and "pending=51.000012" in prior_irq and "joined=1" in prior_irq
    failed_client = run(raw.replace("client_ok", "client_error_b"))
    assert "path=3" in failed_client and "joined=1" in failed_client
    before_client = run(trace(START[:1] + MODE + RETURN + IRQ + START[1:]))
    assert "start=51.000010" in before_client and "pending=51.000007" in before_client
    assert "path=0" in run(raw.replace("worker-110", "worker-111", 1))
    assert "path=2" in run(raw.replace("client_ok", "client_error_a"))
    for bad in (raw[:-1], raw.replace("dropped events: 0", "dropped events: 1"), raw + "LOST EVENTS\n", raw.replace("2 0\n", "2 1\n"),
                raw.replace("irq=439", "irq=443"), raw.replace("12/12", "12/13"),
                raw.replace("worker-115 ( 101)", "worker-115 ( 103)", 1),
                raw.replace("flags=0x400", "flags=(fault)")):
        run(bad, 1)
    # Synthesize both D1 callers, shadow, pre-trigger clear and ISR W1C.
    writes = [(115, f"grc_{code}: (vs_drm) arg=0x{reg:x} val=0x1")
              for code, reg in zip("HLDBSPMNORTX", (0, 0x58000, 0x8c000, 0x8c004,
                                                0xb606c, 0x80008, 0xd4004, 0xd4004,
                                                0xb6000, 0xb6000, 0xb6004, 0xd403c))]
    enable = [(115, "grc_E: (vs_drm) arg=0x0")]
    commit = [(115, "grc_C: (vs_drm) arg=0x0")]
    ack = [(0, "grc_A: (vs_drm) arg=0x80008 val=0x6000001")]
    def sequence(extra):
        return trace(START + enable + MODE + extra + IRQ[:2] + ack + IRQ[2:] + RETURN)

    events = enable + writes[:5] + commit + writes[5:]
    stream = sequence(events)
    ops = run(stream).splitlines()[4:7]
    assert "prior=1 cut=0" in ops[0]
    tokens = [word for line in ops for word in line.split()[2:] if "=" not in word]
    assert "".join(t[0] for t in tokens) == "EHLDBSCPMNORTXQA"
    assert all(t[1] == "s" for t in tokens[:-2])
    assert tokens[-1].startswith("Ai") and tokens[-1].endswith("800081")
    assert tokens[-2].startswith("Qi")
    assert [int(t[2:10], 16) for t in tokens] == [51000008+i for i in (*range(14), 15, 16)]
    clipped = run(sequence(events * 3))
    assert "cut=1" in clipped and "Ai" in clipped and "Qi" in clipped
    assert "cut=1" in run(stream.replace("seqno=12", "seqno=13", 1))
    # Exceed the internal bound before the signal, then after it.
    flood = writes[:1] * 1025
    assert "cut=1" in run(sequence(flood).replace("grc_H 40", "grc_H 1025"))
    late = trace(START + MODE + IRQ + RETURN + flood).replace("grc_H 40", "grc_H 1025")
    assert "cut=0" in run(late)
    assert "Cx" in run(stream.replace("worker-115 ( 101) [002] d.... 51.000014", "worker-111 ( 101) [002] d.... 51.000014"))
    for bad in (stream.replace("grc_E 40 0", "grc_E 40 1"),
                stream.replace("grc_H 40 0", "grc_H 0 0"),
                stream.replace("grc_C 40 0", "grc_E 40 0"),
                stream.replace("grc_A 40 0\n", ""),
                stream.replace("arg=0x80008", "arg=(fault)"),
                stream.replace("arg=0x58000", "arg=0x12345678")):
        run(bad, 1)
    # Callback identity follows the calling thread, not Composer or the CPU.
    direct, worker = vblank(115, "F"), vblank(491, "W")
    combined = direct[:1] + worker[:1] + direct[1:] + worker[1:] + direct[1:2]
    base = START + worker + MODE + combined
    valid = trace(base + overflow_irq() + RETURN)
    report = run(valid.replace("worker-491 ( 101)", "worker-491 ( 491)"))
    assert "vb=0,1,0/1,1,1 last=W" in report and " Fs" in report
    assert " Wx" in report and " Vs" in report and "ov=00000000@" in report
    assert "joined=1" in report and "ov=unknown" in result
    assert "vb=0,0,0/0,0,0" in run(trace(START + MODE + direct[:1] + direct[2:] + IRQ + RETURN))
    for word in (1, 2, 0x80000001, 0xffffffff):
        assert f"ov={word:08x}@" in run(trace(START + MODE + overflow_irq(word) + RETURN))
    mixed = valid.replace("value=0x1", "value=0x6000001").replace("80008 val=0x1", "80008 val=0x6000001")
    assert "ov=unknown" in run(mixed)
    assert "ov=00000000@" in run(mixed.replace("status=0x1", "status=0x6000001"))
    for bad in ("offset=0x83014", "one=0x1", "two=0x1", "status=0x2"):
        field = bad.split("=")[0]
        old = next(x for x in valid.split() if x.startswith(field + "="))
        assert "ov=unknown" in run(valid.replace(old, bad))
    bracket = overflow_irq()
    for i in (1, 3, 4):
        for replacement in ([], [bracket[i]] * 2, [(99, bracket[i][1])]):
            changed = bracket[:i] + replacement + bracket[i+1:]
            if replacement and replacement[0][0] == 99:
                run(trace(START + MODE + changed + RETURN), 1)
            else:
                assert "ov=unknown" in run(trace(START + MODE + changed + RETURN))
    foreign = bracket[:5] + bracket[-1:] + bracket[:4] + bracket[5:]
    assert "ov=unknown" in run(trace(START + MODE + foreign + RETURN))
    moved = "".join(line.replace("[002]", "[003]") if "grc_Z:" in line else line
                    for line in valid.splitlines(keepends=True))
    assert "ov=unknown" in run(moved)
    for bad in (valid.replace("word=0x0", "word=(fault)"),
                valid.replace("arg=0xb6000", "arg=0xb6004"),
                valid.replace("grc_Z 40 0", "grc_Z 40 1"),
                valid.replace("grc_I 40 0\n", "")):
        run(bad, 1)
    # Report the first failed predicate without leaking any raw fields.
    def rejection(data, reason):
        p = subprocess.run([binary], input=data, text=True, capture_output=True, timeout=15)
        assert p.returncode == 1 and not p.stdout
        assert p.stderr == f"frame unavailable reason={reason}\n", p.stderr

    rejection(valid.replace("word=0x0", "word=(fault)"), "event-Z")
    rejection(valid.replace("arg=0xb6000", "arg=0xb6004"), "event-V")
    rejection(trace(START + direct[:1] * 2), "event-F")
    rejection(valid.replace("grc_Z 40 0", "grc_Z 40 1"), "profile-miss")
    rejection(valid.replace("grc_Z 40 0", "grc_Z 0 0"), "profile-hits")
    rejection(valid.replace("grc_Z 40 0\n", ""), "profile-missing")
    rejection(valid.replace("grc_Z 40 0", "grc_Z bad"), "profile-fields")
    rejection(valid.replace("grc_Z 40 0", "grc_Z 40 0\ngrc_Z 40 0"), "profile-duplicate")
    rejection(trace([]), "hal")
    rejection(raw.replace("entries-written:", "other:"), "header")
    rejection(raw.replace("entries-written: ", "entries-written: 9"), "entries")
    rejection(raw.replace("51.000001", "120.000000"), "time")
    rejection(raw + "private\n", "parse")
    rejection(raw + "LOST EVENTS\n", "lost")
    rejection(raw + "truncated", "short-line")
    broken = valid.replace("word=0x0", "word=(fault)").replace("grc_Z 40 0", "grc_Z 40 1")
    rejection(broken, "event-Z")
    rejection(broken.replace("dropped events: 0", "dropped events: 1"), "dropped")
    rejection(broken.replace("commit overrun: 0", "commit overrun: 1"), "commit-overrun")
    rejection(broken.replace("overrun: 0", "overrun: 1", 1), "overrun")
    rejection(broken.replace("overrun: 0\n", "overrun: 0\noverrun: 0\n", 1), "stats-duplicate")
    rejection(broken.replace("dropped events: 0\n", ""), "stats-missing")
    # Only an exact idle G with no live callback can be counted.
    def with_idle(extra):
        return idle_trace(START + MODE + extra + overflow_irq() + RETURN)

    isolated = with_idle([IDLE_G])
    control = isolated.replace(IDLE_PREFIX + " [002] d.... 51.000007: grc_G",
                               "worker-712 ( 712) [002] d.... 51.000007: grc_G")
    assert control != isolated
    assert run(isolated) == run(control).rstrip() + " idleG=1\n"
    assert "vb=0,0,0/0,0,1" in run(with_idle([IDLE_G, direct[1]]))
    repeated = with_idle([IDLE_G, IDLE_G]).replace(IDLE_PREFIX + " [002]", IDLE_PREFIX + " [003]", 1)
    assert run(repeated).endswith(" idleG=2\n")
    for prefix in ("worker-0 ( 0)", IDLE_PREFIX.replace("0 ", "0x "),
                   IDLE_PREFIX.replace("-------", "      1"), IDLE_PREFIX.replace("-------", "unknown"),
                   IDLE_PREFIX.lstrip(), IDLE_PREFIX.replace("-0", "-00")):
        rejection(isolated.replace(IDLE_PREFIX, prefix, 1), "idle-format")
    for path in (direct, worker):
        for i in (1, 2):
            conflict = with_idle(path[:i] + [IDLE_G] + path[i:])
            rejection(conflict, "idle-active")
            rejection(conflict.replace(IDLE_PREFIX + " [002]", IDLE_PREFIX + " [003]", 1), "idle-active")
            rejection(conflict.replace(IDLE_PREFIX, "worker-0 ( 0)", 1), "idle-format")
        rejection(with_idle(path[:1] + path), "event-" + path[0][1][4])
    for code in "FWV":
        rejection(isolated.replace("grc_G:", "grc_" + code + ":"), "event-" + code)
    rejection(isolated.replace("grc_G 40 0", "grc_G 0 0"), "profile-hits")
    rejection(isolated.replace("grc_G 40 0", "grc_G 40 1"), "profile-miss")
    rejection(isolated.replace("grc_G 40 0\n", ""), "profile-missing")
    rejection(isolated.replace("dropped events: 0", "dropped events: 1"), "dropped")
    rejection(isolated.replace("word=0x0", "word=(fault)"), "event-Z")
    for i in range(len(bracket) + 1):
        inside = idle_trace(START + MODE + bracket[:i] + [IDLE_G] + bracket[i:] + RETURN)
        summary = run(inside)
        assert "joined=1" in summary and "ov=00000000@" in summary and summary.endswith(" idleG=1\n")
    exercise_te(run, rejection)
    sites = subprocess.run(["python3", str(Path(__file__).with_name("check-frame-sites.py"))],
                           capture_output=True, text=True)
    assert sites.returncode == 0, sites.stdout + sites.stderr
    print("frame sites:", sites.stdout.strip())
    selftest = subprocess.run(["python3", str(Path(__file__).with_name("check-frame-sites.py")),
                               "--self-test"], capture_output=True, text=True)
    assert selftest.returncode == 0, selftest.stdout + selftest.stderr
    print("frame site self-test: ok")
    decision = subprocess.run(["python3", str(Path(__file__).with_name("check-te-decision.py")),
                               "--self-test"], capture_output=True, text=True)
    assert decision.returncode == 0, decision.stdout + decision.stderr
    print("te decision self-test: ok")
    writer = subprocess.run(["python3", str(Path(__file__).with_name("test-stock-composer-sites.py"))],
                            capture_output=True, text=True)
    assert writer.returncode == 0, writer.stdout + writer.stderr
    print(writer.stdout.strip())
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        binary = os.getenv("FRAME_TEST_BINARY")
        if not binary:
            binary = Path(tmp) / "frame"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-DFRAME_REPLAY",
                            Path(__file__).with_name("stock-composer-frame.c"), "-o", binary], check=True)
        print(exercise(binary), end="")

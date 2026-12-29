#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fuzz the v99 TE codec against its strict decoder without a device."""
import os
from pathlib import Path
import random
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).with_name
HARNESS = HERE("test-stock-composer-te-codec.c")
DECODER = runpy.run_path(str(HERE("decode-stock-composer-te.py")))
DECODE = DECODER["decode"]
FIELDS = DECODER["FIELDS"]
RESULTS = DECODER["RESULTS"]
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
MUTATIONS = ALPHABET + "=+/ .!\t\u00e9"
MAX_TIME = 120000000
ROUNDTRIPS = 12000
MUTATION_CASES = 8000
HIGH_FLAGS = (8, 16, 32, 64, 128)
LOW_FLAGS = (0, 1, 2, 4, 5, 6)
SAN_ENV = {"ASAN_OPTIONS": "abort_on_error=1",
           "UBSAN_OPTIONS": "halt_on_error=1:print_stacktrace=1"}

assert FIELDS[:3] == ["baseline_us", "last_compare_us", "first_te_read_us"]
assert FIELDS[3:6] == ["result", "flags", "comparisons"]


def row(state):
    return [state[name] for name in FIELDS]


def base(**changes):
    state = dict(baseline_us=100, last_compare_us=200, first_te_read_us=0,
                 result=1, flags=0, comparisons=2)
    for name in FIELDS[6:]:
        state[name] = 0
    state.update(changes)
    return state


def random_state(rng, index):
    result = rng.randrange(1, len(RESULTS))
    flags = rng.choice(LOW_FLAGS) | rng.getrandbits(5) << 3
    if index % 997 == 0:
        flags = rng.choice(LOW_FLAGS) | HIGH_FLAGS[index // 997 % 5]
    if result > 3:
        state = base(result=result, comparisons=0, baseline_us=0,
                     last_compare_us=0, flags=flags)
        for name in FIELDS[6:]:
            state[name] = 0
        return state
    start = rng.randrange(1, MAX_TIME)
    end = rng.randrange(start, MAX_TIME)
    irq_mask, outside_mask = rng.randrange(4), rng.randrange(4)
    reads = rng.randrange(255)
    irq_reads = rng.randrange(reads + 1)
    outside_reads = reads - irq_reads
    if irq_mask and not irq_reads:
        irq_reads = 1
    if outside_mask and not outside_reads:
        outside_reads = 1
    reads = irq_reads + outside_reads
    calls = rng.randrange(256)
    return base(
        baseline_us=start, last_compare_us=end,
        first_te_read_us=rng.randrange(start, end + 1) if irq_mask | outside_mask else 0,
        result=result, flags=flags,
        comparisons=1 if result == 3 else rng.randrange(2, 256),
        reads=reads, irq_reads=irq_reads, outside_reads=outside_reads,
        irq_te_mask=irq_mask, outside_te_mask=outside_mask,
        dispatches=rng.randrange(256), rising=rng.randrange(256),
        falling=rng.randrange(256), calls=calls,
        accepted=rng.randrange(calls + 1), count_adds=rng.randrange(256),
        wakes=rng.randrange(256), clears=rng.randrange(256),
        enables=rng.randrange(256),
        initial_count_low_byte=(rng.getrandbits(32) if index % 10 == 0
                                else rng.randrange(256)))


def check_row(decoded):
    assert isinstance(decoded, dict)
    result = RESULTS.index(decoded["result"])
    flags = decoded["flags"]
    assert 1 <= result < len(RESULTS)
    assert flags & 3 != 3
    first = decoded["first_te_read_us"]
    if result <= 3:
        assert 0 < decoded["baseline_us"] <= decoded["last_compare_us"] < MAX_TIME
        assert not first or decoded["baseline_us"] <= first <= decoded["last_compare_us"]
        assert ((result == 3 and decoded["comparisons"] == 1) or
                (result != 3 and decoded["comparisons"] >= 2))
    else:
        assert (not decoded["baseline_us"] and not decoded["last_compare_us"]
                and not first and not decoded["comparisons"]), decoded
        assert not any(decoded[name] for name in FIELDS[6:]), decoded
    assert decoded["reads"] == decoded["irq_reads"] + decoded["outside_reads"]
    assert decoded["irq_te_mask"] <= 3 and decoded["outside_te_mask"] <= 3
    assert bool(first) == bool(decoded["irq_te_mask"] | decoded["outside_te_mask"])
    assert decoded["accepted"] <= decoded["calls"]


class Harness:
    def __init__(self, binary, env=None):
        self.binary = binary
        self.env = dict(os.environ, **(env or {}))

    def run(self, rows):
        text = "".join(" ".join(str(value) for value in item) + "\n"
                       for item in rows)
        proc = subprocess.run([str(self.binary)], input=text, text=True,
                              capture_output=True, timeout=60, env=self.env)
        assert proc.returncode == 0, (proc.returncode, proc.stderr[-2000:])
        lines = proc.stdout.splitlines()
        assert len(lines) == len(rows), (len(lines), len(rows), proc.stderr[-500:])
        return lines

    def empty(self):
        proc = subprocess.run([str(self.binary)], input="empty\n", text=True,
                              capture_output=True, timeout=60, env=self.env)
        assert proc.returncode == 0, proc.stderr
        return proc.stdout.strip()

    def layout(self):
        proc = subprocess.run([str(self.binary)], input="layout\n", text=True,
                              capture_output=True, timeout=60, env=self.env)
        assert proc.returncode == 0, proc.stderr
        offsets = {}
        for line in proc.stdout.splitlines():
            name, value = line.split("=", 1)
            offsets[name] = int(value)
        assert list(offsets) == ["size"] + FIELDS, list(offsets)
        assert offsets["size"] >= 30
        values = [offsets[name] for name in FIELDS]
        assert len(set(values)) == len(values), values
        assert 0 <= min(values) and max(values) < offsets["size"]
        assert offsets["baseline_us"] < offsets["last_compare_us"]
        assert (offsets["comparisons"] < offsets["result"]
                < offsets["flags"] < offsets["initial_count_low_byte"])
        counts = [offsets[name] for name in FIELDS[6:20]]
        assert counts == sorted(counts)


def compare(state, decoded):
    for name in FIELDS:
        expected = state[name]
        if name == "result":
            expected = RESULTS[expected]
        elif name == "initial_count_low_byte":
            expected &= 255
        assert decoded[name] == expected, (name, expected, decoded[name])


def roundtrips(harness, rng, stats):
    states = [random_state(rng, index) for index in range(ROUNDTRIPS)]
    assert {state["result"] for state in states} == set(range(1, len(RESULTS)))
    assert all(any(state["flags"] & bit for state in states)
               for bit in HIGH_FLAGS)
    outputs = harness.run([row(state) for state in states])
    tokens = []
    for state, output in zip(states, outputs):
        assert output.startswith("ok:"), (output, state)
        token = output[3:]
        assert len(token) == 40
        decoded = DECODE(token)
        check_row(decoded)
        compare(state, decoded)
        if len(tokens) < 256 and rng.randrange(48) == 0:
            tokens.append(token)
    stats["roundtrips"] += len(states)
    assert tokens
    return tokens


def mutations(rng, tokens, stats):
    accepted = 0
    for _ in range(MUTATION_CASES):
        token = rng.choice(tokens)
        index = rng.randrange(len(token))
        kind = rng.randrange(6)
        if kind == 0:
            changed = token[:index] + rng.choice(MUTATIONS) + token[index + 1:]
        elif kind == 1:
            changed = token[:index] + token[index + 1:]
        else:
            changed = token[:index] + rng.choice(MUTATIONS) + token[index:]
        try:
            decoded = DECODE(changed)
        except ValueError:
            stats["rejected"] += 1
            continue
        except Exception as error:  # noqa: BLE001 - the decoder must not crash
            raise AssertionError((changed, error)) from error
        check_row(decoded)
        stats["accepted"] += 1
        accepted += 1
    stats["mutations"] += MUTATION_CASES
    assert accepted, "no mutated token survived decoding"


def boundary(harness, stats):
    cases = []

    def expect(state, outcome):
        cases.append((state, outcome))

    # Results 1..5 encode. Result 0 is never emitted.
    expect(base(result=0), "valueerror")
    expect(base(result=6), "valueerror")
    expect(base(result=1, comparisons=255), "ok")
    expect(base(result=2), "ok")
    expect(base(result=3, comparisons=1), "ok")
    expect(base(result=3, comparisons=2), "valueerror")
    expect(base(result=3, comparisons=0), "valueerror")
    expect(base(result=2, comparisons=1), "valueerror")
    expect(base(result=2, comparisons=3), "ok")

    # Ordered comparison times, all inside the decoder's 120 s horizon.
    expect(base(baseline_us=1, last_compare_us=1), "ok")
    expect(base(baseline_us=1, last_compare_us=MAX_TIME - 1), "ok")
    expect(base(baseline_us=0, last_compare_us=0), "valueerror")
    expect(base(last_compare_us=0), "valueerror")
    expect(base(last_compare_us=MAX_TIME), "valueerror")
    expect(base(baseline_us=201, last_compare_us=200), "valueerror")
    expect(base(first_te_read_us=100, irq_te_mask=1, irq_reads=1, reads=1), "ok")
    expect(base(first_te_read_us=200, irq_te_mask=1, irq_reads=1, reads=1), "ok")
    expect(base(first_te_read_us=150, irq_te_mask=1, irq_reads=1, reads=1), "ok")
    expect(base(first_te_read_us=99, irq_te_mask=1, irq_reads=1, reads=1), "valueerror")
    expect(base(first_te_read_us=201, irq_te_mask=1, irq_reads=1, reads=1), "valueerror")
    expect(base(first_te_read_us=150), "valueerror")
    expect(base(first_te_read_us=0, irq_te_mask=1, irq_reads=1, reads=1), "valueerror")

    # Flags keep bits 0/1 mutually exclusive; every documented bit survives.
    expect(base(flags=3), "valueerror")
    expect(base(flags=7), "valueerror")
    expect(base(flags=255), "valueerror")
    expect(base(flags=4), "ok")
    expect(base(flags=254), "ok")
    for bit in HIGH_FLAGS:
        expect(base(flags=bit), "ok")
    expect(base(flags=2 | 4 | 8 | 16 | 32 | 64 | 128), "ok")
    expect(base(first_te_read_us=0), "ok")

    # Failed gets carry no samples at all, not even a zero-time row.
    for result in (4, 5):
        zero = base(result=result, comparisons=0, baseline_us=0,
                    last_compare_us=0)
        expect(zero, "ok")
        expect(dict(zero, baseline_us=1), "valueerror")
        expect(dict(zero, last_compare_us=1), "valueerror")
        expect(dict(zero, first_te_read_us=1), "valueerror")
        expect(dict(zero, flags=1), "ok")
        expect(dict(zero, flags=112), "ok")
        expect(dict(zero, flags=254), "ok")
        expect(dict(zero, flags=3), "valueerror")
        expect(dict(zero, flags=255), "valueerror")
        expect(dict(zero, comparisons=1), "valueerror")
        expect(dict(zero, reads=1, irq_reads=1), "valueerror")
        expect(dict(zero, initial_count_low_byte=1), "valueerror")
    # The flags byte lies outside the decoder's sample check (which starts
    # at comparisons), so a failed get may deliberately retain flags.
    expect(base(result=4, comparisons=0, baseline_us=0, last_compare_us=0,
                flags=4), "ok")
    expect(base(result=5, comparisons=0, baseline_us=0, last_compare_us=0,
                flags=5), "ok")

    # Count consistency, mask width and accepted<=calls.
    expect(base(reads=2, irq_reads=1, outside_reads=1), "ok")
    expect(base(reads=2, irq_reads=1, outside_reads=0), "valueerror")
    expect(base(irq_te_mask=4), "valueerror")
    expect(base(irq_te_mask=255), "valueerror")
    # A mask is not tied to a read on its own side.
    expect(base(first_te_read_us=150, reads=1, outside_reads=1,
                irq_te_mask=3), "ok")
    expect(base(accepted=1, calls=1), "ok")
    expect(base(accepted=2, calls=1), "valueerror")
    expect(base(accepted=1, calls=0), "valueerror")
    many = base(reads=255, irq_reads=255, irq_te_mask=3,
                first_te_read_us=150, accepted=255, calls=255)
    expect(many, "ok")
    expect(base(calls=256), "limit")
    expect(base(dispatches=256), "limit")
    expect(base(initial_count_low_byte=0xFFFFFFFF), "ok")

    outputs = harness.run([row(state) for state, _ in cases])
    token = None
    for (state, outcome), output in zip(cases, outputs):
        if outcome == "limit":
            assert output.startswith("bad:") and "limit" in output, output
            stats["limits"] += 1
            continue
        assert output.startswith("ok:")
        raw = output[3:]
        if outcome == "valueerror":
            try:
                DECODE(raw)
            except ValueError:
                stats["rejected"] += 1
                continue
            raise AssertionError(("decoder accepted", state, DECODE(raw)))
        decoded = DECODE(raw)
        check_row(decoded)
        compare(state, decoded)
        token = token or raw
        stats["boundary"] += 1

    assert token
    # A zero-phase state writes an empty field, which the 40-character rule
    # rejects; the optional prefix, length and alphabet are otherwise exact.
    assert harness.empty() == "empty"
    try:
        DECODE("")
    except ValueError:
        stats["rejected"] += 1
    else:
        raise AssertionError("decoder accepted an empty te field")
    stats["empty"] += 1
    assert DECODE(token)["result"] == "timeout"
    assert DECODE("te=" + token)["result"] == "timeout"
    for changed in (token[:-1], token + "A", token[:39] + "=",
                    token[:1] + "+" + token[1:], token[:1] + "/" + token[1:],
                    token[:5] + "=" + token[6:], token[:5] + " " + token[6:],
                    token[:7] + "." + token[8:], token[:9] + "\u00e9" + token[10:],
                    "A" * 40, "te="):
        try:
            DECODE(changed)
        except ValueError:
            stats["rejected"] += 1
            continue
        raise AssertionError(("decoder accepted", changed))
    for unavailable in ("invalid", "limit", "te=invalid", "te=limit"):
        assert DECODE(unavailable) == {"unavailable": unavailable.removeprefix("te=")}
    stats["alphabet"] += 1


def suite(harness, stats):
    harness.layout()
    stats["layouts"] += 1
    rng = random.Random(1002)
    tokens = roundtrips(harness, rng, stats)
    mutations(rng, tokens, stats)
    boundary(harness, stats)


def build(tmp, name, flags):
    binary = tmp / name
    proc = subprocess.run(
        ["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
         "-Wno-unused-function", *flags, str(HARNESS), "-o", str(binary)],
        text=True, capture_output=True)
    assert proc.returncode == 0, proc.stderr
    return binary


def sanitizer_flags(tmp):
    flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    source = tmp / "probe.c"
    source.write_text("int main(void) { int a[2] = {1, 2}; volatile int i = 1;"
                      " return a[i] - 2; }\n")
    binary = tmp / "probe"
    try:
        proc = subprocess.run(["cc", *flags, str(source), "-o", str(binary)],
                              text=True, capture_output=True)
        if proc.returncode:
            return None
        subprocess.run([str(binary)], check=True, capture_output=True,
                       timeout=30, env=dict(os.environ, **SAN_ENV))
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    return flags


def main():
    assert shutil.which("cc"), "cc is required"
    stats = dict(roundtrips=0, mutations=0, accepted=0, rejected=0,
                 limits=0, boundary=0, alphabet=0, layouts=0, empty=0)
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        suite(Harness(build(tmp, "te-codec", [])), stats)
        flags = sanitizer_flags(tmp)
        if flags:
            suite(Harness(build(tmp, "te-codec-san", flags), SAN_ENV), stats)
        sanitizer = "passed" if flags else "skipped"
    print(f"TE codec: {stats['roundtrips']} round-trips, {stats['mutations']} "
          f"mutations ({stats['accepted']} consistent, {stats['rejected']} "
          f"rejected), {stats['boundary'] + stats['alphabet'] + stats['empty']} "
          f"boundary, {stats['limits']} limits, {stats['layouts']} layouts, "
          f"{stats['empty']} empty; sanitizer {sanitizer}")


if __name__ == "__main__":
    main()

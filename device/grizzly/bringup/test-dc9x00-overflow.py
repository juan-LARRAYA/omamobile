#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline D1 overflow attribution after v95. No tracefs or device access."""
from itertools import permutations


def overflow(events, key, pending):
    """Model one selected IRQ, already joined to the exact output fence.

    key = (CPU, TID, IRQ invocation ordinal). Preserve record order even
    for equal timestamps. Each row is (key, site, register tuple).
    """
    if not pending & 1:
        return None
    rows = [(site, args) for owner, site, args in events if owner == key]
    # Require the ISR caller as well as a matching IRQ bracket. Timeout
    # and disable paths use the same acknowledging register helper.
    if [site for site, _ in rows] != [
            "enter", "isr", "Q", "A", "overflow", "signal", "handled"]:
        return None
    if rows[2][1] != (pending,) or rows[3][1] != (0x80008, pending):
        return None
    # Before MOV w24,w0 at 0x3280c: w22, w25, w26, w28 and w0.
    args = rows[4][1]
    if len(args) != 5 or args[:4] != (pending, 0x80014, 0, 0):
        return None
    return args[4] if 0 <= args[4] <= 0xffffffff else None


def check():
    key = (0, 42, 1)
    bits = 0x06000001
    rows = [(key, "enter", ()), (key, "isr", ()), (key, "Q", (bits,)),
            (key, "A", (0x80008, bits)),
            (key, "overflow", (bits, 0x80014, 0, 0, 0)),
            (key, "signal", ()), (key, "handled", ())]
    assert overflow(rows, key, bits) == 0
    for order in permutations(rows[1:6]):
        replay = rows[:1] + list(order) + rows[6:]
        assert (overflow(replay, key, bits) == 0) == (replay == rows)
    for i, row in enumerate(rows):
        assert overflow(rows[:i] + rows[i+1:], key, bits) is None
        assert overflow(rows[:i] + [row] + rows[i:], key, bits) is None
    for other in ((1, 42, 1), (0, 43, 1), (0, 42, 2), (0, 42, 0)):
        foreign = (other, *rows[4][1:])
        assert overflow(rows[:4] + [foreign] + rows[5:], key, bits) is None
        assert overflow([foreign] + rows, key, bits) == 0
    for i, value in enumerate((1, 0x83014, 1, 1, -1)):
        args = list(rows[4][2])
        args[i] = value
        bad = (key, "overflow", tuple(args))
        assert overflow(rows[:4] + [bad] + rows[5:], key, bits) is None
    for word in (0, 1, 2, 0x80000001, 0xffffffff):
        sample = (key, "overflow", (*rows[4][2][:4], word))
        assert overflow(rows[:4] + [sample] + rows[5:], key, bits) == word
    assert overflow(rows, key, bits & ~1) is None
    print("D1 synthetic overflow association passed. Zero differs from missing.")


if __name__ == "__main__":
    check()

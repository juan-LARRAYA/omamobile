#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Counterexamples for the two direct STARTs in the saved v98 window."""
from itertools import product

# Boot microseconds, in collector order. These are CPU probe times.
SITES = "HDSFFHDSHDSCPNRTQA"
TIMES = (55393917, 55393926, 55393936, 55420549, 55646497, 55646519,
         55646525, 55646536, 55646554, 55646557, 55646560, 55646565,
         55646569, 55646574, 55646581, 55646587, 55650835, 55650838)
F1, F2 = TIMES[3:5]
P, R, T, Q, ACK = (TIMES[SITES.index(k)] for k in "PRTQA")
WARNING, ENTRY, OVERFLOW, SIGNAL = 55528874, 55650821, 55650847, 55650880


def replay(origin, edge, samples, clear):
    # Grant a working clear, no competing edges, zero overflow and
    # identical TE bits. One possible edge source per history. An
    # earlier writer surviving until the edge is a hypothesis only.
    assert origin < edge < ENTRY and P < clear < R
    assert all(T < t < ENTRY for t in samples)
    pending = edge > clear
    observed = (0x06000000 | int(pending), 0, SIGNAL if pending else None)
    return observed, tuple(t <= edge for t in samples)


def check():
    assert len(SITES) == len(TIMES) and all(a < b for a, b in zip(TIMES, TIMES[1:]))
    assert F1 < WARNING < F2 < TIMES[9] < TIMES[10] < P < R < T
    assert ENTRY < Q < ACK < OVERFLOW < SIGNAL
    assert (F2-F1, P-F2, T-P, Q-T, SIGNAL-Q) == (225948, 72, 18, 4248, 45)
    expected = (0x06000001, 0, SIGNAL)
    clear, edge = P + 1, T + 100
    # A sole completed and cleared edge cannot account for Q.
    for source in (F1, F2):
        assert replay(source, P-1, (edge, edge), clear)[0] != expected
        # A deferred start between effective clear and READY can.
        assert replay(source, R-1, (edge, edge), clear) == (expected, (False, False))
    # Even granting READY as the sole source, sampling before or after
    # the edge is unobserved. Two logical groups stress atomicity.
    for source in (F1, F2, R, T):
        states = set()
        for samples in product((edge-1, edge+1), repeat=2):
            observed, active = replay(source, edge, samples, clear)
            assert observed == expected
            states.add(active)
        assert len(states) == 4
        assert {a for a, b in states if a == b} == {False, True}
    print("v98 replay passed. Neither START origin nor active generation is unique.")


if __name__ == "__main__":
    check()

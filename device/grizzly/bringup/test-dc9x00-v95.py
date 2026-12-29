#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay v95 software observations against hypothetical output-0 edges."""
from itertools import product

# Microseconds from boot. Only Q retains the full word. D and S name
# observed write sites, not a claim about independent physical banks.
OPS = (
    (55601881, "H", 0), (55601893, "D", 0), (55601904, "S", 0),
    (55854383, "H", 0), (55854388, "D", 0), (55854392, "S", 0),
    (55854400, "H", 1), (55854403, "D", 1), (55854406, "S", 1),
    (55854413, "C", 0), (55854417, "P", 1), (55854423, "N", 0),
    (55854430, "R", 1), (55854436, "T", 1), (55858807, "Q", 0x06000001),
    (55858810, "A", 1), (55858841, "fence", 1),
)
TIME = {name: us for us, name, _ in OPS}
TE = 0x06000000


def replay(clear, edges, transfers):
    # Synthetic hardware times. Grant ordered programming and even
    # identical final active state by Q. A sticky bit merges edges.
    assert TIME["P"] < clear < TIME["Q"]
    assert TIME["T"] < min(transfers) <= max(transfers) < TIME["Q"]
    pending = False
    contributors = []
    for us, source in sorted((*edges, (clear, "clear"))):
        assert us < TIME["Q"]
        if source == "clear":
            contributors.clear()
            pending = False
        else:
            assert source != "request" or us > TIME["T"]
            contributors.append((source, tuple(t <= us for t in transfers)))
            pending = True

    # Hold the observed TE pair fixed without assuming TE caused a start.
    # Model the stock event already armed with context 1, sequence 1.
    word = TE | int(pending)
    observed = tuple((us, name, word if name == "Q" else value)
                     for us, name, value in OPS
                     if pending or name not in ("A", "fence"))
    return observed, contributors


def check():
    assert TIME["T"] - TIME["P"] == 19
    assert TIME["Q"] - TIME["T"] == 4371
    assert TIME["fence"] - TIME["Q"] == 34
    early = TIME["P"] + 1
    old = (TIME["P"] + 2, "other")
    new = (TIME["T"] + 100, "request")
    both = (new[0] - 1,) * 2
    # A drained stale edge alone cannot explain Q. A late clear can
    # instead erase the requested edge. Neither alone matches the trace.
    for clear, edges in ((early, [(early - 2, "old")]), (new[0] + 1, [new])):
        assert replay(clear, edges, both)[0] != OPS

    # A clear delayed past the request can also leave only a later edge.
    late = (new[0] + 2, "other")
    trace, seen = replay(new[0] + 1, [new, late], both)
    assert trace == OPS and seen == [("other", (True, True))]

    outcomes = set()
    for edges in ([old], [new], [old, new], [late]):
        for transfers in product((new[0] - 1, new[0] + 1), repeat=2):
            trace, seen = replay(early, edges, transfers)
            assert trace == OPS
            outcomes.add(tuple(seen))
    sole = {events[0][1] for events in outcomes
            if len(events) == 1 and events[0][0] == "request"}
    assert sole == set(product((False, True), repeat=2))
    assert any(len(events) > 1 for events in outcomes)
    assert (("other", (True, True)),) in outcomes
    # Even requiring both groups to transfer together leaves old and new.
    assert {d for d, s in sole if d == s} == {False, True}
    print("v95 replay passed: source, coalescing and transfer remain ambiguous.")


if __name__ == "__main__":
    check()

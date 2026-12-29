#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Counterexamples for inferring an output-0 latch from software ordering."""
from collections import defaultdict
from itertools import permutations


def histories():
    # Assume even stronger observations than v94: an effective W1C and a
    # serialized trigger before the ISR. Hardware can still progress.
    for order in permutations(("clear", "trigger", "apply", "start", "read")):
        pos = order.index
        if not pos("clear") < pos("trigger") < pos("read"):
            continue
        if pos("apply") < pos("trigger") or pos("start") > pos("read"):
            continue
        # The observed IRQ has bit 0 set. An earlier edge was cleared.
        if pos("start") < pos("clear"):
            continue
        # An older request can start late. Even for a new request,
        # shadow application before start needs independent proof.
        for source in ("old", "new"):
            if source == "new" and pos("start") < pos("trigger"):
                continue
            visible = tuple(x for x in order if x in ("clear", "trigger", "read"))
            yield visible, order, source, pos("apply") < pos("start")


def check():
    observations = defaultdict(set)
    exclusive = set()
    for visible, order, source, applied in histories():
        observations[visible].add((source, applied))
        if source == "new":
            exclusive.add(applied)
        if source == "old" and order.index("start") < order.index("trigger"):
            print("Late prior frame:", *order)
        if source == "new" and not applied and order.index("apply") < order.index("read"):
            print("New state at ISR but old state at start:", *order)

    assert len(observations) == 1
    assert next(iter(observations.values())) >= {
        ("old", False), ("new", False), ("new", True)
    }
    assert exclusive == {False, True}
    print("Neither observed order nor a sole trigger proves shadow transfer.")


if __name__ == "__main__":
    check()

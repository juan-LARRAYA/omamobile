# SPDX-License-Identifier: MIT
"""Validate the CPU 0 history appended to a retained D1 UIC send."""
import re


def idle_history(body, send_us):
    match = re.search(rb" idle_state=(-?\d+) state_age_us=(-?\d+) entry_age_us=(-?\d+)$", body)
    if not match or any(body.count(key) != 1 for key in
                        (b"idle_state=", b"state_age_us=", b"entry_age_us=")):
        raise ValueError("missing or duplicate idle history")
    state, age, entry = map(int, match.groups())
    if not (-2 <= state <= 255 and -1 <= age <= send_us and -1 <= entry <= send_us):
        raise ValueError("invalid CPU 0 state or age")
    if state == -2:
        valid = age == entry == -1
    elif state == -1:
        valid = age >= 0 and (entry == -1 or entry >= age)
    else:
        valid = age == entry and age >= 0
    if not valid:
        raise ValueError("inconsistent pre-send history")
    return state, age, entry

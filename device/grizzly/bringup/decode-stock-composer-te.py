#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Decode one v99 te= field from an independently verified frame record."""
import argparse
import base64
import json
import re
import struct

FIELDS = """baseline_us last_compare_us first_te_read_us result flags comparisons
reads irq_reads outside_reads irq_te_mask outside_te_mask dispatches rising falling
calls accepted count_adds wakes clears enables initial_count_low_byte""".split()
RESULTS = ("", "timeout", "queued-change", "immediate-change", "panel-get-error",
           "core-get-error")


def decode(token):
    token = token.removeprefix("te=")
    if token in ("invalid", "limit"):
        return {"unavailable": token}
    if not re.fullmatch(r"[a-zA-Z0-9_-]{40}", token):
        raise ValueError("expected one complete v99 field")
    data = struct.unpack(">3I18B", base64.urlsafe_b64decode(token))
    row = dict(zip(FIELDS, data, strict=True))
    start, end, first, result, flags, comparisons = data[:6]
    if not (1 <= result < len(RESULTS)) or flags & 3 == 3:
        raise ValueError("invalid result or flags")
    if result <= 3:
        if not (0 < start <= end < 120000000 and (not first or start <= first <= end)):
            raise ValueError("invalid comparison times")
        if (result == 3 and comparisons != 1) or (result != 3 and comparisons < 2):
            raise ValueError("invalid comparison count")
    elif start or end or first or any(data[5:]):
        raise ValueError("unexpected samples after failed get")
    if (row["reads"] != row["irq_reads"] + row["outside_reads"] or
            row["irq_te_mask"] > 3 or row["outside_te_mask"] > 3 or
            bool(first) != bool(row["irq_te_mask"] | row["outside_te_mask"]) or
            row["accepted"] > row["calls"]):
        raise ValueError("inconsistent observation counts")
    row["result"] = RESULTS[result]
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("field")
    args = parser.parse_args()
    try:
        print(json.dumps(decode(args.field), indent=2))
    except ValueError as error:
        parser.error(str(error))

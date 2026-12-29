#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check attended-trial records for the properties the PR promises.

Decreasing trial IDs fail. Missing prose markers are warnings only.
Offline checks cannot establish whether a trial was authorized.
"""
import re
import sys
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "TRIALS-M1.md"
ALSO = (Path(__file__).resolve().parents[1] / "BRINGUP-M1.md",)
HEADING = re.compile(r"^###### Attended v(\d+)\b")
HARD = {}
# The fresh-backup rule dates from the v71 decision; earlier sections are not
# faulted for it.
FRESH_FROM = 71
SOFT = {"return": r"\breturn(ed)?\b", "approval": r"approv", "fresh backup": r"\bfresh\b", "verification": r"verif",
        "stock a": r"stock a"}


def sections(lines):
    current = None
    for number, line in enumerate(lines, 1):
        match = HEADING.match(line)
        if match:
            if current:
                yield current
            current = {"trial": int(match.group(1)), "line": number, "body": [],
                       "offline": "offline" in line.lower()}
        elif line.startswith("##### ") or line.startswith("#### "):
            if current:
                yield current
                current = None
        elif current is not None:
            current["body"].append(line)
    if current:
        yield current


LINK = re.compile(r"\]\(#([^)]+)\)")
REL = re.compile(r"\]\((?!https?:|#)([^)#]+)")


def anchors(text):
    found = set()
    for line in text.splitlines():
        if line.startswith("#"):
            slug = re.sub(r"[^a-z0-9 -]", "", line.lstrip("# ").lower()).strip()
            found.add(slug.replace(" ", "-"))
    return found


def broken_anchors(text):
    have = anchors(text)
    return [f"line {n}: #{m}" for n, line in enumerate(text.splitlines(), 1)
            for m in LINK.findall(line) if m not in have]


def broken_paths(text, base):
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for target in REL.findall(line):
            if not (base / target).exists():
                found.append(f"line {number}: {target}")
    return found


def check(text):
    hard, soft = [], []
    previous = 0
    for section in sections(text.splitlines()):
        body = "\n".join(section["body"]).lower()
        if section["offline"] or "no live probes" in body or "needs separate approval" in body \
                and "return" not in body:
            continue
        for name, pattern in HARD.items():
            if not re.search(pattern, body):
                hard.append(f"v{section['trial']} (line {section['line']}): no {name}")
        for name, pattern in SOFT.items():
            if name in ("fresh backup", "verification") and section["trial"] < FRESH_FROM:
                continue
            if not re.search(pattern, body):
                soft.append(f"v{section['trial']} (line {section['line']}): no {name}")
        if section["trial"] < previous:
            hard.append(f"v{section['trial']} (line {section['line']}): id decreased")
        previous = max(previous, section["trial"])
    for missing in broken_anchors(text):
        hard.append(f"broken anchor {missing}")
    return hard, soft


def self_test():
    good = """###### Attended v10 and fence
Approved one trial. A fresh nine-partition backup verified on the phone.
One B boot. Warm return requested. Stock A passed the postflight.
"""
    bad = """###### Attended v09 and fence
A boot happened.
"""
    failures = 0
    hard, soft = check(good)
    if hard or soft:
        print("self-test FAIL clean record:", hard, soft)
        failures += 1
    else:
        print("self-test ok   clean record")
    _hard, soft = check(bad)
    if soft:
        print("self-test ok   sparse record rejected")
    else:
        print("self-test FAIL sparse record accepted")
        failures += 1
    order, _ = check("###### Attended v9 a\nApproved. Returned.\n###### Attended v8 b\nApproved. Returned.\n")
    if any("decreased" in line for line in order):
        print("self-test ok   decreasing id rejected")
    else:
        print("self-test FAIL decreasing id accepted")
        failures += 1
    hard, _ = check("###### Attended v9 a\nSee [x](#attended-v9-a) and [y](#nope).\n")
    paths = broken_paths("See [p](missing.md) and [q](BRINGUP-M1.md).", DOC.parent)
    if len(paths) == 1 and "missing.md" in paths[0]:
        print("self-test ok   relative path checked")
    else:
        print("self-test FAIL relative path check", paths)
        failures += 1
    if any("broken anchor" in line for line in hard):
        print("self-test ok   broken anchor found")
    else:
        print("self-test FAIL broken anchor missed")
        failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    text = DOC.read_text()
    hard, soft = check(text)
    for doc in (DOC, *ALSO):
        body = doc.read_text()
        for missing in broken_paths(body, doc.parent):
            tag = "" if doc == DOC else doc.name + " "
            hard.append(f"{tag}broken path {missing}")
    count = sum(1 for _ in sections(text.splitlines()))
    print(f"attended sections={count} inline-offline skipped hard={len(hard)} warn={len(soft)}")
    for line in hard:
        print("FAIL", line)
    for line in soft:
        print("WARN", line)
    sys.exit(1 if hard else 0)

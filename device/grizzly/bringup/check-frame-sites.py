#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Static audit of the D1 frame/TE probe tables: uniqueness, address
collisions, argument order against the decoder, and the supplemental cap.

No device and no signed artifact: this reads only the two tables in
stock-composer-frame.sh. It catches the wiring class of bug that a boot would
otherwise be spent on (duplicate address, reordered args, over-cap row set).
`--self-test` proves the checks still fire on synthetic breakage.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "stock-composer-frame.sh"
TE = HERE / "stock-composer-te.h"
DOC = HERE.parent / "TRIALS-M1.md"
DECODER = HERE / "decode-stock-composer-te.py"
SUPPLEMENTAL_LIMIT = 32
MODULES = {"", "vs_drm:", "gs_panel:", "panel_gs_pkcgda:"}


def tables(text):
    def rows(name):
        body = text.split(f"{name}='")[1].split("'")[0]
        out = []
        for line in body.splitlines():
            parts = line.strip().split()
            if parts:
                out.append((parts[0], parts[1:]))
        return out

    te = [(n, a[0], a[1:]) for n, a in rows("stock_te_sites")]
    frame = [(p.split(":")[0], [p.split(":", 1)[1]], [])
             for p in text.split("stock_frame_sites='")[1].split("'")[0].split()]
    return te, frame


def field_orders():
    """Encoder field array vs decoder FIELDS[3:], canonicalised."""
    block = TE.read_text().split("unsigned fields[] = {", 1)[1].split("};", 1)[0]
    enc = []
    for item in block.replace("\n", " ").split(","):
        item = item.split("?")[-1]
        item = item.split(":")[-1]
        item = item.split("|")[-1]
        item = item.replace("t->", "").replace("c->", "")
        item = item.split("&")[0]
        item = item.strip().strip("() ").rstrip(")")
        if item:
            enc.append(item)
    dec_block = DECODER.read_text().split('FIELDS = """', 1)[1].split('""".split()', 1)[0]
    dec = dec_block.split()[3:]
    alias = {"dispatch": "dispatches", "rise": "rising", "fall": "falling",
             "outside": "outside_reads", "outside_bits": "outside_te_mask",
             "irq_bits": "irq_te_mask", "adds": "count_adds",
             "initial": "initial_count_low_byte"}
    return [alias.get(e, e) for e in enc], dec


def orders_ok(enc, dec):
    return len(enc) == 18 and enc == dec


def audit(te, frame):
    failures = []

    def fail(msg):
        failures.append(msg)

    names = [r[0] for r in te] + [r[0] for r in frame]
    for n in sorted({n for n in names if names.count(n) > 1}):
        fail(f"duplicate probe name: {n}")

    exact = {}
    for name, symbol, _args in te:
        base, _, off = symbol.partition("+0x")
        exact.setdefault((base, int(off, 16)), []).append(name)
    for name, spec, _args in frame:
        base, _, off = ("vs_drm:" + spec[0]).partition("+0x")
        exact.setdefault((base, int(off, 16)), []).append(name)
    for (base, off), holders in exact.items():
        if len(holders) > 1:
            fail(f"{base}+{off:#x} registered {len(holders)} times: {holders}")

    for name, _symbol, args in te:
        keys = [a.split("=")[0] for a in args if "=" in a]
        if keys and keys != list("abcde")[:len(keys)]:
            fail(f"{name}: args out of order {keys}")
        if len(keys) > 5:
            fail(f"{name}: more than five args")

    for name, symbol, _args in te:
        module = symbol.split(":")[0] + ":" if ":" in symbol else ""
        if module not in MODULES:
            fail(f"{name}: module {module} not in the saved set")
    tags = [name for name, _spec, _args in frame]
    for tag in sorted({t for t in tags if tags.count(t) > 1}):
        fail(f"frame tag {tag} used more than once")
    for name, spec, _args in frame:
        if ":" in spec[0]:
            fail(f"{name}: frame site carries a module the writer also adds")

    supplemental = [n for n, _s, a in te if a and not n.startswith(("pm_", "ph_", "fs_"))]
    if len(supplemental) > SUPPLEMENTAL_LIMIT:
        fail(f"{len(supplemental)} supplemental rows exceed the {SUPPLEMENTAL_LIMIT} row cap")

    enc, dec = field_orders()
    if not orders_ok(enc, dec):
        fail(f"encoder/decoder field order differs: {enc} vs {dec}")

    return failures, (len(te), len(frame), len(names), len(supplemental), len(exact))


def self_test():
    base_te = [("a", "f+0x10", ["a=%x0:x32"]), ("b", "f+0x20", [])]
    base_frame = [("C", ["g+0x10"], [])]
    cases = [
        ("clean", base_te, base_frame, 0),
        ("dup name", base_te + [("a", "h+0x40", [])], base_frame, 1),
        ("dup address", base_te, base_frame + [("D", ["g+0x10"], [])], 1),
        ("reordered args", [("a", "f+0x10", ["b=%x1:x32", "a=%x0:x32"])], base_frame, 1),
        ("duplicate tag", base_te, [("C", ["a+0x1"], []), ("C", ["b+0x2"], [])], 1),
        ("bad module", [("a", "other:x+0x1", [])], base_frame, 1),
        ("frame with module", base_te, [("C", ["vs_drm:x+0x1"], [])], 1),
        ("over cap", [("s%d" % i, "f+0x%x" % (0x100 + i), ["a=%x0:x32"])
                      for i in range(SUPPLEMENTAL_LIMIT + 1)], [], 1),
    ]
    failures = 0
    real_enc, real_dec = field_orders()
    if orders_ok(real_enc, real_dec):
        print("self-test ok   field order")
    else:
        print("self-test FAIL real field order")
        failures += 1
    if orders_ok(real_enc[::-1], real_dec):
        print("self-test FAIL reversed field order accepted")
        failures += 1
    else:
        print("self-test ok   reversed order rejected")
    for label, te, frame, want in cases:
        got = len(audit(te, frame)[0])
        if (got > 0) != (want > 0):
            print(f"self-test FAIL {label}: {got} failures, wanted {'some' if want else 'none'}")
            failures += 1
        else:
            print(f"self-test ok   {label}")
    return 1 if failures else 0


def list_sites():
    te, frame = tables(SCRIPT.read_text())
    for name, symbol, args in te:
        print(f"te    {name:12} {symbol:44} {' '.join(args)}")
    for name, spec, _args in frame:
        print(f"frame {name:12} vs_drm:{spec[0]}")


def main(argv):
    if "--self-test" in argv:
        return self_test()
    if "--list" in argv:
        list_sites()
        return 0
    te, frame = tables(SCRIPT.read_text())
    found, stats = audit(te, frame)
    doc = DOC.read_text().split("###### Offline v103 fence sends", 1)[-1]
    declared = re.findall(r"X\((\w+), (\d+)\)", TE.read_text().split("#define TE_ENUM")[0])
    if declared != [(name, str(len(args))) for name, _, args in te]:
        found.append("TE registration and parser fields differ")
    for name, _, args in te:
        if name.startswith(("pm_", "ph_", "fs_")) and (len(args) > 1 or
                any(not re.fullmatch(r"a=%x(?:[0-9]|[12][0-9]|30):x32", arg) for arg in args)):
            found.append(f"{name}: expected at most one scalar register")
    if not re.search(r"char detail\[32\]\[", TE.read_text()):
        found.append("unexpected TE detail cap")
    for pattern, have, label in ((r"adds (\d+) sites", len(te), "added sites"),
                                 (r"emitted (\d+) unique frame kprobes",
                                  len(te) + len(frame) + 2, "rendered kprobes")):
        match = re.search(pattern, doc)
        if match is None:
            found.append(f"doc no longer states the {label} count")
        elif int(match.group(1)) != have:
            found.append(f"doc says {match.group(1)} {label}, tables give {have}")
    print("te_sites=%d frame_sites=%d names=%d supplemental=%d addresses=%d" % stats)
    for line in found:
        print("FAIL", line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

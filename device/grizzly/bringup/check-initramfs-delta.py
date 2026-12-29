#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare two raw v99-family inventory.cpio archives, including member contents."""
import hashlib
import re
import sys
from pathlib import Path

SCRIPT = "grizzly-inventory/stock-composer-trace.sh"
COLLECTOR = "grizzly-composer/trace-collector"
ALLOWED = {SCRIPT, COLLECTOR}


def inventory(blob):
    result = {}
    pos = 0
    while True:
        header = blob[pos:pos + 110]
        if not re.fullmatch(rb"070701[0-9a-fA-F]{104}", header):
            raise ValueError("invalid newc header")
        pos += 110
        size = int(header[54:62], 16)
        length = int(header[94:102], 16)
        raw = blob[pos:pos + length]
        if len(raw) != length or not raw.endswith(b"\0") or b"\0" in raw[:-1]:
            raise ValueError("invalid name")
        name = raw[:-1].decode()
        if not name or name in result:
            raise ValueError("empty or duplicate name")
        pos = (pos + length + 3) & ~3
        body = blob[pos:pos + size]
        pos = (pos + size + 3) & ~3
        if pos > len(blob):
            raise ValueError("truncated archive")
        if name in ALLOWED and int(header[14:22], 16) & 0o170000 != 0o100000:
            raise ValueError("expected regular file")
        result[name] = (header[:54] + header[62:], hashlib.sha256(body).digest())
        if name == "TRAILER!!!":
            if size or any(blob[pos:]) or not ALLOWED <= result.keys():
                raise ValueError("invalid trailer or missing fixture members")
            return result


def compare(old, new, *, expected=ALLOWED, count=None):
    a, b = inventory(old), inventory(new)
    if count is not None and len(a) != count:
        raise ValueError("unexpected archive entry count")
    if list(a) != list(b):
        raise ValueError("member order or names changed")
    changed = set()
    for name in a:
        if a[name][0] != b[name][0]:
            raise ValueError("metadata changed: " + name)
        if a[name][1] != b[name][1]:
            changed.add(name)
    if changed != expected:
        raise ValueError(f"unexpected archive delta: {sorted(changed)}")


def self_test():
    def entry(name, data=b""):
        fields = [0, 0o100755, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name)+1, 0]
        block = b"070701" + b"".join(b"%08x" % x for x in fields) + name.encode() + b"\0"
        return block + bytes(-len(block) % 4) + data + bytes(-len(data) % 4)

    def archive(data):
        return entry(SCRIPT, data) + entry(COLLECTOR, data) + entry("init", b"guard") + entry("TRAILER!!!")

    old, new = archive(b"old"), archive(b"changed")
    compare(old, new)
    for bad in (old, new[:-1], new + b"x", new.replace(b"guard", b"other"),
                new.replace(b"init", b"boot"), entry("init") + new,
                new.replace(b"000081ed", b"000081a4", 1)):
        try:
            compare(old, bad)
        except ValueError:
            continue
        raise AssertionError("accepted unexpected archive")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) == 3:
        try:
            compare(*(Path(p).read_bytes() for p in sys.argv[1:]))
        except (ValueError, OSError) as exc:
            sys.exit(str(exc))
        print("Only the packed trace script and collector changed")
    else:
        sys.exit("usage: check-initramfs-delta.py OLD.cpio NEW.cpio")

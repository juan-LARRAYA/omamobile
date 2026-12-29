#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the offline v101 comparison with synthetic images and newc data."""
import hashlib
from pathlib import Path
import runpy
import tempfile

check = runpy.run_path(str(Path(__file__).with_name("check-v101-build.py")))["check"]


def entry(name, data=b""):
    fields = [0, 0o100755, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0]
    block = b"070701" + b"".join(b"%08x" % x for x in fields) + name.encode() + b"\0"
    return block + bytes(-len(block) % 4) + data + bytes(-len(data) % 4)


def fixture(root, version, count=42):
    images = root / "images"
    images.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in ("boot", "init_boot", "vendor_boot", "vendor_kernel_boot", "dtbo"):
        data = version if name == "init_boot" else name.encode()
        (images / (name + ".img")).write_bytes(data)
        rows.append(f"{hashlib.sha256(data).hexdigest()}  {name}.img\n")
    (images / "SHA256SUMS").write_text("".join(rows))
    (root / "inventory.cpio").write_bytes(
        b"".join(entry(f"f{i}") for i in range(count)) +
        entry("grizzly-inventory/stock-composer-trace.sh", b"script") +
        entry("grizzly-composer/trace-collector", version) +
        entry("init", b"guard") + entry("TRAILER!!!"))


with tempfile.TemporaryDirectory() as tmp:
    old, new = Path(tmp, "old"), Path(tmp, "new")
    fixture(old, b"old")
    fixture(new, b"new")
    check(old, new)

    def rejected(reason):
        try:
            check(old, new)
        except ValueError as exc:
            assert reason in str(exc), exc
            return
        raise AssertionError(reason)

    manifest = new / "images/SHA256SUMS"
    clean = manifest.read_text()
    first = clean.splitlines(keepends=True)[0]
    for bad, reason in ((clean + first, "repeated"), (clean[len(first):], "incomplete"),
                        (clean.replace("boot.img", "wrong.img", 1), "unexpected"),
                        ("g" + clean[1:], "malformed"), (clean + "garbage\n", "malformed")):
        manifest.write_text(bad)
        rejected(reason)
    manifest.write_text(clean)
    (new / "images/boot.img").write_bytes(b"evil")
    rejected("checksum mismatch")
    manifest.write_text(clean.replace(hashlib.sha256(b"boot").hexdigest(),
                                      hashlib.sha256(b"evil").hexdigest()))
    rejected("only init_boot")
    fixture(new, b"new")
    archive = new / "inventory.cpio"
    raw = archive.read_bytes()
    for word in (b"guard", b"script"):
        archive.write_bytes(raw.replace(word, b"x" * len(word)))
        rejected("unexpected archive delta")
    fixture(old, b"old", 41)
    fixture(new, b"new", 41)
    rejected("entry count")
print("v101 manifest, image and archive controls passed")

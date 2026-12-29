#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline verification and recovery for Grizzly D1 NV snapshots."""

import argparse
from datetime import datetime
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat

MODEMS = ("modem_a", "modem_b")
SIZES = dict(devinfo=8192, modem_a=1454374912, modem_b=1454374912,
             modemdp=1048576, nvdata=209715200, nvram=96468992,
             persist=134217728, protect_f=20971520, protect_s=20971520)
DIGEST = re.compile(r"[0-9a-f]{64}")
MIN_FREE = 20_000_000_000
HEADER = "# Grizzly stock RAM rescue: read-only NV backup"
CHECKED = "checked: " + " ".join(sorted(SIZES.keys() - {"devinfo"}))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def preflight(directory):
    free = shutil.disk_usage(directory).free
    require(free >= MIN_FREE, f"Stop. Only {free / 1e9:.2f} GB free. Need 20 GB.")
    return free


def private(path, directory=False):
    st = path.lstat()
    correct = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)
    require(correct and st.st_uid == os.getuid() and not st.st_mode & 0o077,
            f"unsafe type, ownership or permissions for {path.name}")
    return st


def root(path):
    path = Path(path).absolute()
    require(path.resolve(strict=True) == path, "use a physical directory without links")
    private(path, True)
    return path


def metadata(path):
    require(private(path).st_size <= 8192, "oversized metadata")
    return path.read_text(encoding="ascii").splitlines()


def check_file(path, size, digest):
    require(private(path).st_size == size, f"wrong size for {path.name}")
    value = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            value.update(chunk)
    require(value.hexdigest() == digest, f"checksum mismatch for {path.name}")


def reference(label, digest):
    return f"store: {label}.img {digest} nv-modem-store/{digest}/modem.img"


def object_path(store, digest, create=False):
    require(DIGEST.fullmatch(digest), "invalid modem digest")
    folder = root(store) / digest
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    private(folder, True)
    return folder / "modem.img"


def write_image(path, chunks, size, digest):
    with path.open("xb") as target:
        for chunk in chunks:
            require(target.write(chunk) == len(chunk), "short write")
        target.flush()
        os.fsync(target.fileno())
    check_file(path, size, digest)


def cache(store, digest, size, chunks):
    path = object_path(store, digest, create=True)
    # Serialize writers for the same digest. Never replace an existing object.
    # An interrupted transfer leaves only a private, unreferenced partial.
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if os.path.lexists(path):
            check_file(path, size, digest)
            return
        partial = path.with_name(f".modem-{secrets.token_hex(16)}.partial")
        write_image(partial, chunks(), size, digest)
        os.rename(partial, path)
        os.fsync(fd)
    finally:
        os.close(fd)


def verify(directory, store=None):
    directory = root(directory)
    for entry in directory.iterdir():
        private(entry)
    marker = metadata(directory / "NV-BACKUP")
    require(len(marker) in (5, 7) and marker[:2] == [HEADER, "device: grizzly"]
            and marker[3:5] == [CHECKED, "copied, may change: devinfo"],
            "invalid Grizzly manifest")
    datetime.strptime(marker[2], "date: %Y-%m-%dT%H:%M:%SZ")
    nodes = set()
    labels = set()
    for line in metadata(directory / "partitions.txt"):
        label, node, ro, mounted, size = line.split()
        require(label not in labels and str(SIZES.get(label, -1)) == size
                and node not in nodes and re.fullmatch(r"sd[a-e][1-9][0-9]{0,3}", node)
                and (ro, mounted) == ("ro=1", "mounted=0"), "invalid partition inventory")
        nodes.add(node)
        labels.add(label)
    require(labels == SIZES.keys(), "incomplete partition inventory")
    sums = {}
    for line in metadata(directory / "SHA256SUMS"):
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-z_]+)\.img", line)
        require(match and match[2] in SIZES and match[2] not in sums, "invalid checksum list")
        sums[match[2]] = match[1]
    require(sums.keys() == SIZES.keys(), "incomplete checksum list")
    shared = len(marker) == 7
    if shared:
        require(store is not None and marker[5:] == [reference(k, sums[k]) for k in MODEMS],
                "missing store or invalid references")
    paths = {}
    for name, size in SIZES.items():
        path = directory / (name + ".img")
        if shared and name in MODEMS:
            require(not os.path.lexists(path), "ambiguous local modem image")
            path = object_path(store, sums[name])
        check_file(path, size, sums[name])
        paths[name] = path
    return paths, sums, marker[:5]


def publish(directory, inventory, marker, sums, store):
    def save(name, lines):
        with (directory / name).open("x", encoding="ascii") as out:
            out.write("\n".join(lines) + "\n")
            out.flush()
            os.fsync(out.fileno())

    for label, size in SIZES.items():
        path = (object_path(store, sums[label]) if store and label in MODEMS
                else directory / (label + ".img"))
        check_file(path, size, sums[label])
    save("partitions.txt", inventory)
    save("SHA256SUMS", [f"{sums[k]}  {k}.img" for k in sorted(sums)])
    refs = [reference(k, sums[k]) for k in MODEMS] if store else []
    save("NV-BACKUP", marker + refs)


def convert(source, dest, store, compact):
    paths, sums, marker = verify(source, store)
    preflight(dest.parent)
    if compact:
        preflight(root(store))
    dest.mkdir(mode=0o700)
    for name, path in paths.items():
        with path.open("rb") as src:
            def chunks():
                return iter(lambda: src.read(1024 * 1024), b"")
            if compact and name in MODEMS:
                cache(store, sums[name], SIZES[name], chunks)
            else:
                write_image(dest / (name + ".img"), chunks(), SIZES[name], sums[name])
    publish(dest, metadata(source / "partitions.txt"), marker, sums, store if compact else None)
    verify(dest, store)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "compact", "materialize", "preflight"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--store", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "preflight":
            print(f"{preflight(args.directory)/1e9:.2f} GB available")
            return
        if args.action == "verify":
            require(args.destination is None, "verify takes one backup")
            verify(args.directory, args.store)
        else:
            require(args.destination is not None, "provide a new destination")
            require(args.action != "compact" or args.store, "compact requires --store")
            convert(args.directory, args.destination, args.store, args.action == "compact")
        print("All nine Grizzly images verified.")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"NV operation stopped. {exc}\n")


if __name__ == "__main__":
    main()

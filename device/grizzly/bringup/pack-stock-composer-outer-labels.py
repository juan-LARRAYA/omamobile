#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Append exact D1 outer-root linker configs as a labeled RAM EROFS image.

The stock image, restricted Composer stream, and output stay private. This
script contains hashes and layout only; it performs no phone operation.
"""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import NamedTemporaryFile, TemporaryDirectory


VENDOR_BOOT_SHA256 = "43e5eb394fc4490c26e9c87f9dee7c7d4fde51920260b6340a588b51ae087f23"
BASE_SIZE = 127_569_766
BASE_SHA256 = "f96e714dfaca1bb6c77998fbcaea5a056f9b1158a114ceb38c6e9dfc9e575dbe"
IMAGE_HASHES = {
    "product.erofs": "bd8d0eef88e50ceaccce0cb9e6e3743d323f28fa26ee2eb6d970614b6fdde76f",
    "system.erofs": "c6f0ae1618c8a2e17bcaff2a13bb6f75a300c2e24cc685717c84de19469b5bb2",
    "system_ext.erofs": "91b38410e2f0fb543f15ce0d38341201fe870832f2575b954e58afedeab01c10",
    "vendor.erofs": "05cbd55bced6ca430c9970abe0eaa8820f6047223080ef8c388c83a5d9b1a720",
}
SOURCE_FILES = {
    "linkerconfig/ld.config.txt": (
        0,
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "u:object_r:linkerconfig_file:s0",
    ),
    "system/etc/ld.config.txt": (
        356,
        "850e6c29e68eec2ca97850084052fe8b379f23406b96dec8187edef7dd595421",
        "u:object_r:system_linker_config_file:s0",
    ),
}
IMAGE_ORDER = (*IMAGE_HASHES, "outer_labels.erofs")
IMAGE_UUID = "68ed47fa-7ed1-54ad-bae5-75fc45e9bc83"


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def unpack_sources(vendor_boot, unpack_tool, work):
    unpacked = work / "vendor-boot"
    unpacked.mkdir()
    run("python3", unpack_tool, "--boot_img", vendor_boot, "--out", unpacked,
        stdout=subprocess.DEVNULL)
    fragment = unpacked / "vendor_ramdisk00"
    if not fragment.is_file() or fragment.read_bytes()[:4] != bytes.fromhex("02214c18"):
        raise ValueError("exact D1 first vendor ramdisk fragment missing")
    cpio = work / "vendor_ramdisk00.cpio"
    with cpio.open("xb") as output:
        run("lz4", "-dc", fragment, stdout=output, stderr=subprocess.DEVNULL)
    root = work / "outer-label-root"
    root.mkdir()
    for name, (size, expected, label) in SOURCE_FILES.items():
        content = subprocess.check_output(["bsdtar", "-xOf", str(cpio), name])
        if len(content) != size or hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"D1 vendor ramdisk member differs: {name}")
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        target.chmod(0o644)
        run("xattr", "-w", "security.selinux", label, target)
    return root


def make_labeled_image(root, image, mkfs, fsck, work):
    # macOS arm64 defaults to its 16 KiB page size, which D1's kernel rejects.
    run(mkfs, "-b4096", "--mount-point=/.outer-labels", "--force-uid=0", "--force-gid=0",
        "--workers=1", "--all-time", "-T", "0", "-U", IMAGE_UUID,
        image, root, stdout=subprocess.DEVNULL)
    superblock = image.read_bytes()[1024:1040]
    if superblock[:4] != bytes.fromhex("e2e1f5e0") or superblock[12] != 12:
        raise ValueError("labeled EROFS must use 4096-byte blocks")
    checked = work / "checked-labels"
    checked.mkdir()
    run(fsck, f"--extract={checked}", "--xattrs", image,
        stdout=subprocess.DEVNULL)
    extracted = {str(p.relative_to(checked)) for p in checked.rglob("*") if p.is_file()}
    if extracted != set(SOURCE_FILES):
        raise ValueError(f"unexpected labeled EROFS files: {extracted}")
    for name, (size, expected, label) in SOURCE_FILES.items():
        path = checked / name
        actual = subprocess.check_output(
            ["xattr", "-p", "security.selinux", str(path)], text=True).strip()
        if path.stat().st_size != size or sha256(path) != expected or actual != label:
            raise ValueError(f"labeled EROFS roundtrip differs: {name}")


def unpack_base(archive, work):
    if archive.stat().st_size != BASE_SIZE or sha256(archive) != BASE_SHA256:
        raise ValueError("restricted D1 Composer archive differs")
    raw = work / "base.tar"
    with raw.open("xb") as output:
        run("zstd", "-q", "-d", "-c", archive, stdout=output)
    images = work / "images"
    images.mkdir()
    with tarfile.open(raw) as stream:
        members = stream.getmembers()
        if [m.name for m in members] != list(IMAGE_HASHES) or not all(
                m.isfile() and m.size > 4096 for m in members):
            raise ValueError("restricted D1 Composer image inventory differs")
        for member in members:
            target = images / member.name
            with stream.extractfile(member) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
            if sha256(target) != IMAGE_HASHES[member.name]:
                raise ValueError(f"Composer partition differs: {member.name}")
    return images


def pack(images, output):
    with NamedTemporaryFile(prefix=".grizzly-outer-labels-", suffix=".tar.zst",
                            dir=output.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            with subprocess.Popen(["zstd", "-q", "-3", "-c"],
                                  stdin=subprocess.PIPE, stdout=temporary) as compressor:
                with tarfile.open(fileobj=compressor.stdin, mode="w|",
                                  format=tarfile.USTAR_FORMAT) as stream:
                    for name in IMAGE_ORDER:
                        path = images / name
                        entry = tarfile.TarInfo(name)
                        entry.size = path.stat().st_size
                        entry.mtime = entry.uid = entry.gid = 0
                        entry.mode = 0o644
                        with path.open("rb") as source:
                            stream.addfile(entry, source)
                compressor.stdin.close()
                if compressor.wait():
                    raise ValueError("Composer archive compression failed")
            if temporary_path.stat().st_size > 150_000_000:
                raise ValueError("Composer archive exceeds receiver limit")
            temporary_path.chmod(0o600)
            os.replace(temporary_path, output)
        finally:
            temporary_path.unlink(missing_ok=True)


def verify_output(output, images, work):
    raw = work / "output.tar"
    with raw.open("xb") as stream:
        run("zstd", "-q", "-d", "-c", output, stdout=stream)
    with tarfile.open(raw) as stream:
        members = stream.getmembers()
        if [m.name for m in members] != list(IMAGE_ORDER) or not all(
                m.isfile() for m in members):
            raise ValueError("repacked Composer image inventory differs")
        for member in members:
            expected = images / member.name
            data = stream.extractfile(member).read()
            if len(data) != expected.stat().st_size or \
               hashlib.sha256(data).hexdigest() != sha256(expected):
                raise ValueError(f"repacked image differs: {member.name}")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vendor_boot", type=Path)
    parser.add_argument("base_composer_archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--unpack-tool", type=Path, required=True)
    parser.add_argument("--mkfs", type=Path, required=True)
    parser.add_argument("--fsck", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(Path(__file__).resolve().parents[3]):
        parser.error("private D1 images must be written outside the repository")
    if output.exists():
        parser.error("refusing to overwrite an existing output")
    if sha256(args.vendor_boot) != VENDOR_BOOT_SHA256:
        parser.error("vendor_boot differs from the checked D1 image")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="grizzly-outer-labels-", dir=output.parent) as temp:
        work = Path(temp)
        root = unpack_sources(args.vendor_boot, args.unpack_tool, work)
        images = unpack_base(args.base_composer_archive, work)
        make_labeled_image(root, images / "outer_labels.erofs", args.mkfs,
                           args.fsck, work)
        try:
            pack(images, output)
            verify_output(output, images, work)
        except Exception:
            output.unlink(missing_ok=True)
            raise
    print(f"{output}: {output.stat().st_size} bytes sha256={sha256(output)}")


if __name__ == "__main__":
    main()

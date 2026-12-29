#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Add labeled, exact D1 factory outer libraries to the private RAM payload.

No factory bytes or output image may be committed. The source manifest is
public so the exact vendor ramdisk members and expected hashes are reviewable.
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import NamedTemporaryFile, TemporaryDirectory


VENDOR_BOOT_SHA256 = "43e5eb394fc4490c26e9c87f9dee7c7d4fde51920260b6340a588b51ae087f23"
BASE_SIZE = 127570193
BASE_SHA256 = "751ffe7e3a01161bd67be43ffd7ce30f3432f47cd22163a0d5fee8da808b8890"
MANIFEST_SHA256 = "8467ba9c5405e8cb20e103a2274618dce846bb378e5b6bb1c2000861250c90f3"
IMAGE_HASHES = {
    "product.erofs": "bd8d0eef88e50ceaccce0cb9e6e3743d323f28fa26ee2eb6d970614b6fdde76f",
    "system.erofs": "c6f0ae1618c8a2e17bcaff2a13bb6f75a300c2e24cc685717c84de19469b5bb2",
    "system_ext.erofs": "91b38410e2f0fb543f15ce0d38341201fe870832f2575b954e58afedeab01c10",
    "vendor.erofs": "05cbd55bced6ca430c9970abe0eaa8820f6047223080ef8c388c83a5d9b1a720",
    "outer_labels.erofs": "32efcb0fd54811a70aaf57111a2878f3b71df1327f18369abc7791db0c29d54c",
}
CONFIGS = {
    "linkerconfig/ld.config.txt":
        (0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
         "u:object_r:linkerconfig_file:s0"),
    "system/etc/ld.config.txt":
        (356, "850e6c29e68eec2ca97850084052fe8b379f23406b96dec8187edef7dd595421",
         "u:object_r:system_linker_config_file:s0"),
}
IMAGE_ORDER = tuple(IMAGE_HASHES)
IMAGE_UUID = "68ed47fa-7ed1-54ad-bae5-75fc45e9bc83"


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def manifest(path):
    if sha256(path) != MANIFEST_SHA256:
        raise ValueError("exact D1 init closure manifest differs")
    rows = {}
    for line in path.read_text().splitlines()[1:]:
        match = re.fullmatch(r"(lib[A-Za-z0-9_+.-]+\.so|ld-android\.so) ([1-9][0-9]*) ([a-f0-9]{64})", line)
        if not match or match[1] in rows:
            raise ValueError("invalid or duplicate init closure member")
        rows[match[1]] = (int(match[2]), match[3], "u:object_r:system_lib_file:s0")
    if len(rows) != 30:
        raise ValueError("incomplete exact D1 init closure")
    return rows


def check_files(root, expected):
    files = {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()}
    if files != set(expected):
        raise ValueError("unexpected labeled EROFS file inventory")
    for name, (size, digest, label) in expected.items():
        path = root / name
        if path.is_symlink() or path.stat().st_size != size or sha256(path) != digest:
            raise ValueError(f"labeled file differs: {name}")
        actual = subprocess.check_output(
            ["xattr", "-p", "security.selinux", str(path)], text=True).strip()
        if actual != label:
            raise ValueError(f"labeled file context differs: {name}")


def unpack_base(archive, work):
    if archive.stat().st_size != BASE_SIZE or sha256(archive) != BASE_SHA256:
        raise ValueError("pinned five-part Composer payload differs")
    raw = work / "base.tar"
    with raw.open("xb") as output:
        run("zstd", "-q", "-d", "-c", archive, stdout=output)
    images = work / "images"
    images.mkdir()
    with tarfile.open(raw) as stream:
        members = stream.getmembers()
        if [item.name for item in members] != list(IMAGE_ORDER) or not all(
                item.isfile() and item.size >= 4096 for item in members):
            raise ValueError("five-part Composer inventory differs")
        for item in members:
            target = images / item.name
            with stream.extractfile(item) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
            if sha256(target) != IMAGE_HASHES[item.name]:
                raise ValueError(f"Composer partition differs: {item.name}")
    return images


def add_factory_libraries(vendor_boot, unpack_tool, root, rows, work):
    if sha256(vendor_boot) != VENDOR_BOOT_SHA256:
        raise ValueError("vendor_boot differs from exact D1 image")
    unpacked = work / "vendor-boot"
    unpacked.mkdir()
    run("python3", unpack_tool, "--boot_img", vendor_boot, "--out", unpacked,
        stdout=subprocess.DEVNULL)
    fragment = unpacked / "vendor_ramdisk00"
    if fragment.read_bytes()[:4] != bytes.fromhex("02214c18"):
        raise ValueError("exact D1 first vendor ramdisk fragment missing")
    cpio = work / "vendor_ramdisk00.cpio"
    with cpio.open("xb") as output:
        run("lz4", "-dc", fragment, stdout=output, stderr=subprocess.DEVNULL)
    for name, (size, digest, label) in rows.items():
        member = "system/lib64/" + name
        content = subprocess.check_output(["bsdtar", "-xOf", str(cpio), member])
        if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"factory init library differs: {member}")
        target = root / member
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        target.chmod(0o644)
        run("xattr", "-w", "security.selinux", label, target)


def make_image(images, vendor_boot, unpack_tool, mkfs, fsck, rows, work):
    root = work / "labeled-root"
    root.mkdir()
    run(fsck, f"--extract={root}", "--xattrs", images / "outer_labels.erofs",
        stdout=subprocess.DEVNULL)
    check_files(root, CONFIGS)
    add_factory_libraries(vendor_boot, unpack_tool, root, rows, work)
    expected = dict(CONFIGS)
    expected.update({"system/lib64/" + name: value for name, value in rows.items()})
    check_files(root, expected)
    image = work / "new-outer-labels.erofs"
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
    check_files(checked, expected)
    shutil.copy2(image, images / "outer_labels.erofs")


def pack_and_verify(images, output, work):
    with NamedTemporaryFile(prefix=".grizzly-init-closure-", suffix=".tar.zst",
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
            if not 0 < temporary_path.stat().st_size <= 150_000_000:
                raise ValueError("Composer archive exceeds receiver limit")
            temporary_path.chmod(0o600)
            os.replace(temporary_path, output)
        finally:
            temporary_path.unlink(missing_ok=True)
    raw = work / "output.tar"
    with raw.open("xb") as stream:
        run("zstd", "-q", "-d", "-c", output, stdout=stream)
    with tarfile.open(raw) as stream:
        members = stream.getmembers()
        if [item.name for item in members] != list(IMAGE_ORDER):
            raise ValueError("repacked image inventory differs")
        for item in members:
            expected = images / item.name
            with stream.extractfile(item) as source, expected.open("rb") as original:
                if hashlib.file_digest(source, "sha256").hexdigest() != \
                   hashlib.file_digest(original, "sha256").hexdigest():
                    raise ValueError(f"repacked image differs: {item.name}")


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
    rows = manifest(Path(__file__).with_name("stock-composer-init-closure.txt"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="grizzly-init-closure-", dir=output.parent) as temp:
        work = Path(temp)
        images = unpack_base(args.base_composer_archive, work)
        make_image(images, args.vendor_boot, args.unpack_tool, args.mkfs,
                   args.fsck, rows, work)
        try:
            pack_and_verify(images, output, work)
        except Exception:
            output.unlink(missing_ok=True)
            raise
    print(f"{output}: {output.stat().st_size} bytes sha256={sha256(output)}")


if __name__ == "__main__":
    main()

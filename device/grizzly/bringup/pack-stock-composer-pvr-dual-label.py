#!/usr/bin/env python3
"""Add a second guarded, labeled pvr_sync inode to the exact v52 RAM payload.

Only outer_labels.erofs changes. The input and output stay outside the
repository; no stock partition is written.
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
from tempfile import TemporaryDirectory

INPUT_SIZE = 130997616
INPUT_SHA = "d9248bd58be45ac2ba6b40ee894d20021fc75f578626bdfe22358d7da955e911"
IMAGES = {
    "product.erofs": "bd8d0eef88e50ceaccce0cb9e6e3743d323f28fa26ee2eb6d970614b6fdde76f",
    "system.erofs": "c6f0ae1618c8a2e17bcaff2a13bb6f75a300c2e24cc685717c84de19469b5bb2",
    "system_ext.erofs": "91b38410e2f0fb543f15ce0d38341201fe870832f2575b954e58afedeab01c10",
    "vendor.erofs": "05cbd55bced6ca430c9970abe0eaa8820f6047223080ef8c388c83a5d9b1a720",
    "outer_labels.erofs": "5274c644826a3d8f4bb6f478d5b670b8f7052e76ce46bc7c81a1bab8d9135996",
}
DRM_NODES = (
    ("dri/card0", 226, 0, "u:object_r:graphics_device:s0"),
    ("dri/renderD128", 226, 128, "u:object_r:gpu_device:s0"),
)
PVR_NODE = ("pvr_sync", 10, 289, "u:object_r:gpu_device:s0")
PVR_ALT_NODE = ("pvr_sync-266", 10, 266, "u:object_r:gpu_device:s0")
OLD_UUID = "2742547a-3674-5100-9f7d-8fe1a7ef62bb"
NEW_UUID = "0f8363da-5849-4cfa-9dd4-740714f255d6"


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def extract_regular(fsck, image, root):
    for branch in ("linkerconfig", "system"):
        target = root / branch
        target.mkdir(parents=True)
        run(fsck, f"--extract={target}", "--xattrs", f"--path=/{branch}", image,
            stdout=subprocess.DEVNULL)
    files = sorted(path for path in root.rglob("*") if path.is_file())
    if len(files) != 32 or any(path.is_symlink() for path in root.rglob("*")):
        raise ValueError("outer-label regular file inventory differs")
    return files


def source_tar(path, root, files, nodes):
    with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as stream:
        for file in files:
            name = str(file.relative_to(root))
            label = subprocess.check_output(
                ["xattr", "-p", "security.selinux", str(file)], text=True).strip()
            if label not in ("u:object_r:system_lib_file:s0",
                             "u:object_r:system_linker_config_file:s0",
                             "u:object_r:linkerconfig_file:s0"):
                raise ValueError(f"unexpected regular-file label: {name}")
            entry = tarfile.TarInfo(name)
            entry.size = file.stat().st_size
            entry.mode = stat.S_IMODE(file.stat().st_mode)
            entry.uid = entry.gid = entry.mtime = 0
            entry.pax_headers = {"SCHILY.xattr.security.selinux": label}
            with file.open("rb") as source:
                stream.addfile(entry, source)
        for name, major, minor, label in nodes:
            entry = tarfile.TarInfo(name)
            entry.type = tarfile.CHRTYPE
            entry.mode = 0o666
            entry.uid = entry.gid = entry.mtime = 0
            entry.devmajor, entry.devminor = major, minor
            entry.pax_headers = {"SCHILY.xattr.security.selinux": label}
            stream.addfile(entry)


def make_image(mkfs, fsck, tar, image, uuid):
    run(mkfs, "-b4096", "--tar=f", "--mount-point=/.outer-labels",
        "--force-uid=0", "--force-gid=0", "--workers=1", "--all-time",
        "-T", "0", "-U", uuid, image, tar, stdout=subprocess.DEVNULL)
    run(fsck, image, stdout=subprocess.DEVNULL)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mkfs", type=Path, required=True)
    parser.add_argument("--fsck", type=Path, required=True)
    parser.add_argument("--dump", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(Path(__file__).resolve().parents[3]):
        parser.error("private payload must stay outside the repository")
    if output.exists():
        raise ValueError("refusing to overwrite payload")
    if args.base_archive.stat().st_size != INPUT_SIZE or sha(args.base_archive) != INPUT_SHA:
        raise ValueError("pinned v52 payload differs")

    with TemporaryDirectory(prefix="grizzly-pvr-dual-label-", dir=output.parent) as temp:
        work = Path(temp)
        raw = work / "base.tar"
        with raw.open("xb") as dest:
            run("zstd", "-q", "-d", "-c", args.base_archive, stdout=dest)
        images = work / "images"
        images.mkdir()
        with tarfile.open(raw) as stream:
            members = stream.getmembers()
            if [m.name for m in members] != list(IMAGES) or not all(m.isfile() for m in members):
                raise ValueError("unexpected v52 payload inventory")
            for member in members:
                path = images / member.name
                with stream.extractfile(member) as source, path.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                if sha(path) != IMAGES[member.name]:
                    raise ValueError(f"v52 partition hash differs: {member.name}")

        oldroot = work / "oldroot"
        files = extract_regular(args.fsck, images / "outer_labels.erofs", oldroot)
        original = {str(path.relative_to(oldroot)): sha(path) for path in files}
        old_tar = work / "old.tar"
        source_tar(old_tar, oldroot, files, DRM_NODES + (PVR_NODE,))
        rebuilt = work / "rebuilt-v52.erofs"
        make_image(args.mkfs, args.fsck, old_tar, rebuilt, OLD_UUID)
        if sha(rebuilt) != IMAGES["outer_labels.erofs"]:
            raise ValueError("v52 labeled EROFS did not reproduce byte for byte")

        new_tar = work / "new.tar"
        source_tar(new_tar, oldroot, files, DRM_NODES + (PVR_NODE, PVR_ALT_NODE))
        new_image = work / "outer-labels-v54.erofs"
        make_image(args.mkfs, args.fsck, new_tar, new_image, NEW_UUID)
        checked = work / "checked"
        checked_files = extract_regular(args.fsck, new_image, checked)
        if {str(path.relative_to(checked)): sha(path) for path in checked_files} != original:
            raise ValueError("existing 32 outer files changed")
        summary = subprocess.check_output(
            [str(args.dump), "-s", str(new_image)], text=True)
        blocksize = re.search(r"Filesystem blocksize:\s+(\d+)", summary)
        metadata = re.search(
            r"Filesystem inode metadata start block:\s+(\d+)", summary)
        if not blocksize or int(blocksize.group(1)) != 4096 or not metadata:
            raise ValueError("unexpected EROFS inode layout")
        encoded = new_image.read_bytes()
        for name, major, minor, _ in DRM_NODES + (PVR_NODE, PVR_ALT_NODE):
            details = subprocess.check_output(
                [str(args.dump), "--path=/" + name, str(new_image)], text=True)
            nid = re.search(r"NID:\s+(\d+)", details)
            if ("char dev" not in details or "Inode size: 32" not in details
                    or "Xattr size: 0" in details or not nid):
                raise ValueError(f"labeled character inode missing: {name}")
            # Compact EROFS i_u.rdev is at byte 16. The kernel decodes
            # its 32-bit value with new_decode_dev().
            offset = int(metadata.group(1)) * 4096 + int(nid.group(1)) * 32
            if offset + 20 > len(encoded):
                raise ValueError(f"character inode outside image: {name}")
            rdev = int.from_bytes(encoded[offset + 16:offset + 20], "little")
            actual_major = (rdev >> 8) & 0xfff
            actual_minor = (rdev & 0xff) | ((rdev >> 12) & 0xfff00)
            if (actual_major, actual_minor) != (major, minor):
                raise ValueError(f"character device number differs: {name}")
        shutil.copy2(new_image, images / "outer_labels.erofs")

        out_tar = work / "output.tar"
        with tarfile.open(out_tar, "w", format=tarfile.USTAR_FORMAT) as stream:
            for name in IMAGES:
                path = images / name
                entry = tarfile.TarInfo(name)
                entry.size = path.stat().st_size
                entry.mode = 0o644
                entry.uid = entry.gid = entry.mtime = 0
                with path.open("rb") as source:
                    stream.addfile(entry, source)
        with output.open("xb") as dest:
            run("zstd", "-q", "-3", "-c", out_tar, stdout=dest)
        if output.stat().st_size > 150_000_000:
            output.unlink()
            raise ValueError("receiver size limit exceeded")
        checked_tar = work / "checked-output.tar"
        with checked_tar.open("xb") as dest:
            run("zstd", "-q", "-d", "-c", output, stdout=dest)
        with tarfile.open(checked_tar) as stream:
            members = stream.getmembers()
            if [m.name for m in members] != list(IMAGES):
                output.unlink()
                raise ValueError("repacked payload inventory differs")
            for member in members:
                with stream.extractfile(member) as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != sha(images / member.name):
                        output.unlink()
                        raise ValueError(f"repacked image differs: {member.name}")
        print(f"payload={output.stat().st_size} sha256={sha(output)}")
        print(f"outer_labels.erofs={new_image.stat().st_size} sha256={sha(new_image)}")


if __name__ == "__main__":
    main()

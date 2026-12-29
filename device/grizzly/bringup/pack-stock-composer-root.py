#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pack the audited D1 stock boot-animation display file set into a private stream."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import posixpath
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
PARTS = {"system", "system_ext", "product", "vendor"}
APEX_LINKS = {
    "/system/bin/linker64": "/apex/com.android.runtime/bin/linker64",
    **{f"/system/lib64/{name}.so": f"/apex/com.android.runtime/lib64/bionic/{name}.so"
       for name in ("libc", "libdl", "libdl_android", "libm")},
}
MAX_PAYLOAD = 150_000_000


def relative_name(name):
    parts = name[1:].split("/")
    if not name.startswith("/") or parts[0] not in PARTS or any(
        part in ("", ".", "..") for part in parts
    ):
        raise ValueError(f"invalid display manifest path {name!r}")
    return Path(*parts)


def stage(factory, manifest, report, root):
    if manifest["resource_paths_missing"] or manifest["links"] != APEX_LINKS:
        raise ValueError("unexpected D1 display manifest or APEX links")
    if len(manifest["files"]) + len(APEX_LINKS) != 517 or not {
        "/product/media/bootanimation.zip", "/system/lib64/libEGL_angle.so",
        "/vendor/lib64/egl/libEGL_powervr.so",
    }.issubset(manifest["files"]):
        raise ValueError("expected the measured D1 boot-animation and EGL manifest")
    for name, size in manifest["files"].items():
        relative = relative_name(name)
        source = factory / relative
        if not source.resolve(strict=True).is_relative_to(factory) or source.is_symlink():
            raise ValueError(f"unexpected factory file location {name}")
        info = source.stat()
        if not source.is_file() or info.st_size != size:
            raise ValueError(f"factory file changed {name}")
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(0o755 if info.st_mode & 0o111 else 0o644)
    for name, target in APEX_LINKS.items():
        (root / relative_name(name)).symlink_to(target)
    (root / "linkerconfig").mkdir()
    with ZipFile(report) as archive:
        linker = archive.read("FS/linkerconfig/ld.config.txt")
    if b"[vendor]" not in linker or b"[system]" not in linker or len(linker) > 1 << 20:
        raise ValueError("unexpected stock linker configuration")
    config = root / "linkerconfig/ld.config.txt"
    config.write_bytes(linker)
    subprocess.run([sys.executable, HERE / "stock-composer-init.py", root,
                    "--linker-config", config], check=True)
    if (root / "vendor/odm/etc/init").exists():
        raise ValueError("unexpected ODM init directory in D1 payload")
    (root / "odm").mkdir(exist_ok=True)
    (root / "odm/etc").symlink_to("/vendor/odm/etc")


def tar_stream(root, output):
    def fixed_metadata(info):
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        if info.isdir():
            info.mode = 0o755
        return info

    with output.open("xb") as payload:
        with subprocess.Popen(["zstd", "-q", "-3", "-c"], stdin=subprocess.PIPE,
                              stdout=payload) as compressor:
            with tarfile.open(fileobj=compressor.stdin, mode="w|", format=tarfile.PAX_FORMAT) as archive:
                for path in sorted(root.iterdir()):
                    archive.add(path, arcname=posixpath.basename(path), filter=fixed_metadata)
            compressor.stdin.close()
            if compressor.wait():
                raise ValueError("Composer root compression failed")
    if not 0 < output.stat().st_size <= MAX_PAYLOAD:
        raise ValueError("Composer root exceeds the one-shot transport cap")


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("factory_root", type=Path)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("stock_bugreport", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stage(args.factory_root.resolve(), json.loads(args.manifest.read_text()),
                  args.stock_bugreport, root)
            tar_stream(root, args.output)
        with args.output.open("rb") as payload:
            print(f"{args.output.stat().st_size} bytes sha256={hashlib.file_digest(payload, 'sha256').hexdigest()}")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        cli.exit(1, f"Composer root packing failed: {error}\n")


if __name__ == "__main__":
    main()

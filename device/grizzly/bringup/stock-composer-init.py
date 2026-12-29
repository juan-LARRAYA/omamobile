#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Install the restricted D1 display init into a private, staged RAM root."""

import argparse
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


BOOT_SCRIPT = Path("system/etc/init/hw/init.rc")
STOCK_SCRIPTS = (
    Path("system/etc/init/apexd.rc"),
    Path("system/etc/init/bootanim.rc"),
    Path("system/etc/init/logd.rc"),
    Path("system/etc/init/servicemanager.rc"),
    Path("system/etc/init/surfaceflinger.rc"),
    Path("vendor/etc/init/drm_hwc3.rc"),
    Path("vendor/etc/init/pixel.gralloc.allocator-service.rc"),
)
AUTO_IMPORT_DIRS = (
    "system/etc/init", "system_ext/etc/init", "product/etc/init",
    "vendor/etc/init", "odm/etc/init", "vendor/odm/etc/init",
)
APEX_MODULES = ("com.android.runtime", "com.android.i18n")


def staged_path(root, relative):
    """Reject host-path traversal through extracted Android symlinks."""
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"staged path follows a symlink: {relative}")
    return path


def write_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(0o644)


def configure(root, linkerconfig):
    stock = Path(__file__).with_name("stock-composer-init.rc").read_bytes()
    for line in stock.decode().splitlines():
        if line.startswith("service "):
            executable = line.split()[2].removeprefix("/")
            if not staged_path(root, executable).is_file():
                raise ValueError(f"required D1 executable missing: /{executable}")

    target = staged_path(root, BOOT_SCRIPT)
    allowed = {*STOCK_SCRIPTS, BOOT_SCRIPT}
    for directory in AUTO_IMPORT_DIRS:
        path = staged_path(root, directory)
        for script in path.glob("*.rc"):
            if script.relative_to(root) not in allowed:
                raise ValueError(f"additional Android init script: {script.relative_to(root)}")
    for path in STOCK_SCRIPTS:
        staged_path(root, path)

    apex_list = ElementTree.Element("apex-info-list")
    for name in APEX_MODULES:
        original = f"system/apex/{name}.apex"
        archive = staged_path(root, original)
        with ZipFile(archive) as apex:
            manifest = apex.read("apex_manifest.pb")
            header = bytes((10, len(name))) + name.encode() + bytes((16, 1))
            if not manifest.startswith(header) or "apex_payload.img" not in apex.namelist():
                raise ValueError(f"unexpected D1 APEX name or version in {original}")
        ElementTree.SubElement(apex_list, "apex-info", {
            "moduleName": name,
            "modulePath": f"/{original}",
            "preinstalledModulePath": f"/{original}",
            "versionCode": "1",
            "versionName": "",
            "isFactory": "true",
            "isActive": "true",
            "lastUpdateMillis": "0",
            "provideSharedApexLibs": "false",
        })

    config = linkerconfig.read_bytes()
    if not all(section in config for section in (b"[system]", b"[vendor]",
                                                  b"/apex/com.android.runtime/")):
        raise ValueError("linker configuration lacks the stock system/vendor namespaces")
    config_dir = Path("system/etc/grizzly-composer")
    config_file = staged_path(root, config_dir / "ld.config.txt")
    info_file = staged_path(root, config_dir / "apex-info-list.xml")
    build_prop = staged_path(root, "system/build.prop")
    properties = build_prop.read_bytes().splitlines()
    marker = b"ro.cold_boot_done=true"
    if any(line.partition(b"=")[0].strip() == b"ro.cold_boot_done" and line != marker
           for line in properties):
        raise ValueError("unexpected coldboot marker in staged system/build.prop")
    # Ramdisk setup has already checked its allowlisted device nodes. Android
    # init reads this default before its built-in wait. The stock policy gives
    # ueventd, which this fixture omits, the runtime property setter permission.
    properties = [line for line in properties if line != marker]
    properties.append(marker)
    for path in STOCK_SCRIPTS:
        (root / path).unlink(missing_ok=True)
    write_file(target, stock)
    write_file(config_file, config)
    write_file(info_file, ElementTree.tostring(apex_list, encoding="utf-8"))
    write_file(build_prop, b"\n".join(properties) + b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged_root", type=Path)
    parser.add_argument("--linker-config", type=Path, required=True)
    args = parser.parse_args()
    root = args.staged_root.resolve()
    if not root.is_dir() or root == Path("/"):
        parser.error("expected a private staged Android tree")
    try:
        configure(root, args.linker_config)
    except (OSError, ValueError) as error:
        parser.exit(1, f"restricted D1 init preparation failed: {error}\n")


if __name__ == "__main__":
    main()

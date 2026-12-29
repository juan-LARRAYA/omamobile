# SPDX-License-Identifier: MIT
"""Offline only. Validate MAX77779 parameters against the reviewed Komodo source.
No hardware access or calibration output. The comparison never infers a physical pack.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

SOURCE = ("https://android.googlesource.com/kernel/devices/google/caimito/+/"
          "38a058681d6cefbb95200dc8a5348939773eb9d6/dts/zuma-komodo-battery-data.dtsi")
SHA256 = "75ef90f7de176d9fcae78e0f71bf8e064b83311e6ab2aa45263fe2c48db1e92a"
PACKS = {1: "atl-1k", 2: "cos-2k", 4: "lwn-4k"}


def require(ok):
    if not ok:
        raise ValueError("Unverified Komodo profile data")


def fields(body, key, bits, length):
    width = "" if length == 1 else rf"/bits/\s+{bits}\s*"
    rows = re.findall(rf"max77779,{re.escape(key)}\s*=\s*{width}<([^<>]*)>\s*;", body)
    require(len(rows) == 1)
    cells = tuple(int(s, 0) for s in rows[0].split())
    require(len(cells) == length and all(0 <= n < (1 << bits) for n in cells))
    return cells


def source_profiles(data):
    # Identity also pins the aging table layout, not just lengths and model IDs.
    require(hashlib.sha256(data).hexdigest() == SHA256)
    text = re.sub(r"//[^\n]*|/\*.*?\*/", " ", data.decode("ascii"), flags=re.S)
    result = {}
    for key, name in PACKS.items():
        matches = re.findall(rf"max77779,{name}\s*\{{([^{{}}]*)\}};", text)
        require(len(matches) == 1)
        body, = matches
        require(fields(body, "batt-id-kohm", 32, 1) == (key,))
        table = fields(body, "fg-model", 16, 32)
        params = fields(body, "fg-params", 16, 22)
        require(params[7] and params[9])
        age = fields(body, "fg-aafv", 32, 24)
        require(all(a < b for a, b in zip(age[::4], age[4::4])))
        require(all(0 < n <= 100 for n in age[2::4]))
        result[key] = (table, params, age)
    return result


def age_adjusted(params, row):
    # Android 16 max77779_model_apply_aaf_fullsoc, u16 destination.
    require(len(params) == 22 and len(row) == 4)
    _, _, fullsoc, fus = row
    require(0 < fullsoc <= 100 and 0 <= fus <= 255)
    words = list(params)
    words[5] = fullsoc << 8
    words[18] = (words[18] & 0xfff) | ((fus & 15) << 12)
    return tuple(words)


def expected(profiles, code):
    require(type(code) is int and code in PACKS)
    table, params, age = profiles[code]
    return struct.pack(">32H", *table), struct.pack(">22H", *age_adjusted(params, age[:4]))


def check_candidate(profiles, code, model, params):
    target = expected(profiles, code)
    require((bytes(model), bytes(params)) == target)


def pack_report(data):
    # Only accept the shape produced by a successful read by a pack reader.
    # A file can be edited. The caller checks its origin and freshness.
    def unique(items):
        require(len(items) == len(dict(items)))
        return dict(items)

    report = json.loads(data, object_pairs_hook=unique)
    require(type(report) is dict and set(report) == {"pack_code", "profile_selected_by_reader"})
    require(report["profile_selected_by_reader"] is False)
    code = report["pack_code"]
    require(type(code) is int and code in PACKS)
    return code


def check_tree(profiles, code, tree):
    def prop(node, name):
        return bytes(tree.getprop(node, name))

    require(prop(0, "compatible") == b"google,zumapro-komodo\0google,zumapro\0")
    path = "/soc/usi@108d00c0/i2c@108d0000/fuel-gauge@36"
    node = tree.path_offset(path)
    require(prop(node, "compatible") == b"maxim,max77779-fg\0")
    require(prop(node, "reg") == struct.pack(">I", 0x36))
    require(prop(node, "shunt-resistor-micro-ohms") == struct.pack(">I", 2000))
    check_candidate(profiles, code, prop(node, "maxim,fg-model"), prop(node, "maxim,fg-params"))


def read_file(path, limit):
    require(path.is_file())
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(0 < len(data) <= limit)
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dtsi", type=Path, help=SOURCE)
    p.add_argument("--candidate", type=Path, help="local compiled board DTB, requires Python libfdt")
    p.add_argument("--report", type=Path, help="pack reader JSON from the same physical battery")
    args = p.parse_args()
    if bool(args.candidate) != bool(args.report):
        p.error("Use --candidate and --report together")
    try:
        profiles = source_profiles(read_file(args.dtsi, 65536))
        for code in PACKS:
            expected(profiles, code)
        if args.candidate:
            try:
                import libfdt
            except ImportError:
                p.exit(2, "Python libfdt is needed for DTB checks\n")
            code = pack_report(read_file(args.report, 1024))
            try:
                tree = libfdt.Fdt(read_file(args.candidate, 4 * 1024 * 1024))
                check_tree(profiles, code, tree)
            except libfdt.FdtException:
                p.exit(2, "Invalid board DTB or missing gauge properties\n")
    except (ValueError, OSError, struct.error):
        p.exit(2, "Unverified source, report, board or model parameters\n")
    print(json.dumps(dict(verified_profiles=len(profiles), matches_report=True if args.candidate else None,
                          physical_pack_verified=False, device_writes=0)))


if __name__ == "__main__":
    main()

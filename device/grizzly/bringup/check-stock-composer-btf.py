#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the exact D1 Image BTF offsets used by the passive Composer trace."""

import hashlib
from pathlib import Path
import struct
import sys


IMAGE_SHA256 = "1b9514dd3e43a4a2d86f07787dc6334cea41d3918467316a62ab5e3596f4e4c3"
FIELDS = {
    "kprobe": {"offset": 56, "pre_handler": 64},
    "linux_binprm": {"file": 64},
    "file": {"f_inode": 40, "f_path": 64},
    "path": {"mnt": 0},
    "mount": {"mnt": 32, "mnt_ns": 272, "mnt_id": 332},
    "inode": {"i_sb": 40, "i_ino": 64, "i_size": 80},
    "super_block": {"s_dev": 16, "s_magic": 96},
    "task_struct": {"nsproxy": 2384},
    "nsproxy": {"mnt_ns": 24},
    "mnt_namespace": {"ns": 0},
    "ns_common": {"inum": 16},
}
EXTRA_BYTES = {
    1: lambda count: 4, 2: lambda count: 0, 3: lambda count: 12,
    4: lambda count: 12 * count, 5: lambda count: 12 * count,
    6: lambda count: 8 * count, 7: lambda count: 0, 8: lambda count: 0,
    9: lambda count: 0, 10: lambda count: 0, 11: lambda count: 0,
    12: lambda count: 0, 13: lambda count: 8 * count,
    14: lambda count: 4, 15: lambda count: 12 * count,
    16: lambda count: 0, 17: lambda count: 4, 18: lambda count: 0,
    19: lambda count: 12 * count,
}


def get_btf(image):
    candidates = []
    marker = b"\x9f\xeb\x01\x00"
    offset = 0
    while (offset := image.find(marker, offset)) >= 0:
        if offset + 24 <= len(image):
            _, version, flags, header, types_off, types_len, strings_off, strings_len = (
                struct.unpack_from("<HBBIIIII", image, offset))
            end = offset + header + max(types_off + types_len, strings_off + strings_len)
            if version == 1 and flags == 0 and header == 24 and end <= len(image):
                candidates.append((image[offset + header + types_off:
                                         offset + header + types_off + types_len],
                                   image[offset + header + strings_off:
                                         offset + header + strings_off + strings_len]))
        offset += len(marker)
    if len(candidates) != 1:
        raise ValueError(f"expected one embedded BTF header; found {len(candidates)}")
    return candidates[0]


def check_fields(types, strings):
    def name(offset):
        if offset >= len(strings):
            raise ValueError("bad BTF string offset")
        end = strings.find(b"\0", offset)
        if end < 0:
            raise ValueError("unterminated BTF string")
        return strings[offset:end].decode("ascii")

    found = {}
    position = 0
    while position < len(types):
        if position + 12 > len(types):
            raise ValueError("truncated BTF type")
        name_off, info, _ = struct.unpack_from("<III", types, position)
        kind, count = (info >> 24) & 31, info & 65535
        if kind not in EXTRA_BYTES:
            raise ValueError(f"unsupported BTF kind {kind}")
        length = 12 + EXTRA_BYTES[kind](count)
        if position + length > len(types):
            raise ValueError("truncated BTF members")
        type_name = name(name_off)
        if kind == 4 and type_name in FIELDS:
            members = {}
            for index in range(count):
                member_off, _, bits = struct.unpack_from(
                    "<III", types, position + 12 + 12 * index)
                member_name = name(member_off)
                if member_name in FIELDS[type_name] and bits % 8:
                    raise ValueError(f"unaligned {type_name} member")
                members[member_name] = bits // 8
            observed = {field: members.get(field) for field in FIELDS[type_name]}
            if observed != FIELDS[type_name]:
                raise ValueError(f"{type_name} offsets differ: {observed}")
            found[type_name] = observed
        position += length
    if set(found) != set(FIELDS):
        raise ValueError(f"missing BTF structures: {set(FIELDS) - set(found)}")
    return found


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: check-stock-composer-btf.py FACTORY_IMAGE")
    image = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        raise SystemExit("factory Image hash mismatch")
    found = check_fields(*get_btf(image))
    for type_name, fields in FIELDS.items():
        print(type_name, " ".join(f"{field}={found[type_name][field]}"
                                  for field in fields))


if __name__ == "__main__":
    main()

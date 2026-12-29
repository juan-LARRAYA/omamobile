# SPDX-License-Identifier: MIT
"""Offline tests. Synthetic tables, no phone and no model source needed."""
import hashlib
import json
import struct
import unittest
from unittest import mock

import komodo_profile as p


def source():
    def prop(name, bits, values):
        return f"max77779,{name} = /bits/ {bits} <" + " ".join(map(str, values)) + ">;"

    groups = []
    for code, name in p.PACKS.items():
        age = [n for i in range(6) for n in (i, 2 * i, 90 - i, 240 + code)]
        groups.append(f"max77779,{name} {{ max77779,batt-id-kohm = <{code}>;"
                      + prop("fg-model", 16, [code] * 32)
                      + prop("fg-params", 16, [0x2abc] * 22)
                      + prop("fg-aafv", 32, age) + "};")
    return "".join(groups).encode()


def parse(raw):
    with mock.patch.object(p, "SHA256", hashlib.sha256(raw).hexdigest()):
        return p.source_profiles(raw)


def report(code):
    return json.dumps(dict(pack_code=code, profile_selected_by_reader=False))


class Tree:
    def __init__(self, model, params):
        self.props = {
            (0, "compatible"): b"google,zumapro-komodo\0google,zumapro\0",
            (7, "compatible"): b"maxim,max77779-fg\0",
            (7, "reg"): struct.pack(">I", 0x36),
            (7, "shunt-resistor-micro-ohms"): struct.pack(">I", 2000),
            (7, "maxim,fg-model"): model,
            (7, "maxim,fg-params"): params,
        }

    def getprop(self, node, name):
        return self.props[node, name]

    def path_offset(self, path):
        if path != "/soc/usi@108d00c0/i2c@108d0000/fuel-gauge@36":
            raise ValueError
        return 7


class ProfileTests(unittest.TestCase):
    def test_hash(self):
        with self.assertRaises(ValueError):
            p.source_profiles(source())

    def test_bad_layout(self):
        raw = source()
        for malformed in (raw + raw, raw.replace(b"16 <", b"32 <"), raw.replace(b"<1>", b"<2>"),
                          raw.replace(b"90 241", b"90"), raw.replace(b"90 241", b"101 241")):
            with self.assertRaises(ValueError):
                parse(malformed)

    def test_reports(self):
        for code in range(256):
            if code in {1, 2, 4}:
                self.assertEqual(p.pack_report(report(code)), code)
            else:
                with self.assertRaises(ValueError):
                    p.pack_report(report(code))
        for text in (report(True), report(1.0), report("2"), report(None), "{}", "[]",
                     report(1).replace("false", "true"), report(4).replace("{", '{"pack_code":1,')):
            with self.assertRaises(ValueError):
                p.pack_report(text)

    def test_row(self):
        for fus in range(256):
            initial = [0x2abc] * 22
            expected = initial.copy()
            expected[5] = 90 * 256
            expected[18] = 0xabc + (fus % 16) * 4096
            self.assertEqual(p.age_adjusted(initial, [0, 0, 90, fus]), tuple(expected))

    def test_candidate(self):
        profiles = parse(source())
        for code in p.PACKS:
            data = p.expected(profiles, code)
            t = Tree(*data)
            p.check_tree(profiles, code, t)
            for other in p.PACKS:
                if other != code:
                    with self.assertRaises(ValueError):
                        p.check_tree(profiles, other, t)
            for key in t.props:
                altered = Tree(*data)
                altered.props[key] = altered.props[key][:-1]
                with self.assertRaises(ValueError):
                    p.check_tree(profiles, code, altered)


if __name__ == "__main__":
    unittest.main()

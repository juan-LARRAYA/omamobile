#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check v86 startup framing independently of the shutdown stream."""
from pathlib import Path
import runpy
import unittest

decode = runpy.run_path(str(Path(__file__).with_name("check-stock-ufs-startup.py")))["decode"]
FIRST = b"grizzly-stock-inventory: UFS86 1 data 1 1.000001 cpu=000 uic_enter irq=99|\n"
LAST = (b"grizzly-stock-inventory: UFS86 2 end 4 delivery leaf=99 paired=1 closed=1|"
        b"timing entries=20/20 parsed=20 selected=1 malformed=0 lost=0 lanes=1 complete=1|"
        b"timing profile probes=21 missed=0|\n")


class Startup(unittest.TestCase):
    def test_runtime_pm(self):
        check = runpy.run_path(str(Path(__file__).with_name("check-stock-ufs-startup.py")))["check_rpm"]
        row = (b"rpm lane=1 cpu=0 mask=7 invalid=0 pre=3 count=7 omitted=0 "
               b"idle:1@-13 put:0@-10 putret:0@-10 get:1@8 getret:0@8 send:6@9 exit:0@10")
        check(row, 1, 0, 10, [(6, 9)], True)
        trailing = row.replace(b"count=7", b"count=9") + b" idle:1@11 put:0@12"
        check(trailing, 1, 0, 15, [(6, 9)], True, (1, 22, 22))
        with self.assertRaises(ValueError):
            check(trailing, 1, 0, 15, [(6, 9)], True, (1, 20, 20))
        with self.assertRaises(ValueError):
            check(row.replace(b"count=7", b"count=6").split(b" exit:")[0], 1, 0, 15, [(6, 9)], True)
        tied = (b"rpm lane=1 cpu=6 mask=7 invalid=0 pre=0 count=7 omitted=0 "
                b"idle:1@9 put:0@9 putret:0@9 ipi:0@16 get:1@16 getret:0@16 exit:0@16")
        check(tied, 1, 6, 18, [(0, 16)], True)
        with self.assertRaises(ValueError):
            check(tied, 1, 6, 18, [(0, 16)], True, [(0, 9), (4294967295, 16)])
        for key, bad in ((b"lane=1", b"lane=2"), (b"cpu=0", b"cpu=6"),
                         (b"mask=7", b"mask=3"), (b"pre=3", b"pre=2"),
                         (b"pre=3", b"pre=4"), (b"count=7", b"count=6"),
                         (b"exit:0@10", b"exit:0@11"), (b"put:0@-10", b"put:0@-14"),
                         (b"send:6", b"ipi:6"), (b"getret:0", b"private+0x100")):
            with self.assertRaises(ValueError):
                check(row.replace(key, bad), 1, 0, 10, [(6, 9)], False)
        for key, bad in ((b"putret:0", b"putret:-16"), (b"invalid=0", b"invalid=1"),
                         (b"getret:0", b"get:1"), (b"send:6", b"send:5"),
                         (b"idle:1", b"idle:0"), (b"exit:0", b"idle:1")):
            partial = row.replace(key, bad)
            check(partial, 1, 0, 10, [(6, 9)], False)
            with self.assertRaises(ValueError):
                check(partial, 1, 0, 10, [(6, 9)], True)
        burst = (b"rpm lane=1 cpu=6 mask=7 invalid=0 pre=0 count=212 omitted=200"
                 + 6*b" idle:0@1 exit:0@1")
        check(burst, 1, 6, 10, [], False)
        with self.assertRaises(ValueError):
            check(burst, 1, 6, 10, [], True)

    def test_first_request(self):
        check = runpy.run_path(str(Path(__file__).with_name("check-stock-ufs-startup.py")))["check_first"]
        context = (b"rpm lane=1 cpu=0 mask=7 invalid=0 pre=3 count=15 omitted=3 "
                   b"idle:1@-13 put:0@-10 putret:0@-10 send:6@9" + 4*b" idle:0@12 exit:0@12")
        row = (b"first lane=1 cpu=0 markers=1 start=0 count=7 open=0 "
               b"idle:1@-13 put:0@-10 putret:0@-10 send:6@9 get:1@9 getret:0@10 exit:0@11")
        args = (context, [(6, 9)], 15, True, (1, 22, 22), [], 0, 11)
        check(row, *args)
        for key, bad in ((b"open=0", b"open=1"), (b"markers=1", b"markers=2"),
                         (b"start=0", b"start=1"), (b"getret:0", b"getret:-1"),
                         (b"get:1@9", b"get:1@8"), (b"exit:0@11", b"exit:0@12"),
                         (b"put:0@-10", b"put:0@-11"), (b"getret:0", b"get:1")):
            with self.assertRaises(ValueError):
                check(row.replace(key, bad), *args)
        with self.assertRaises(ValueError):
            check(b"first lane=1 cpu=0 markers=1 start=0 count=9 open=0", *args)
        context = b"rpm lane=1 cpu=6 mask=7 invalid=0 pre=0 count=3 omitted=0 idle:0@1 ipi:0@3 exit:0@3"
        row = b"first lane=1 cpu=6 markers=1 start=0 count=3 open=0 idle:0@1 ipi:0@3 exit:0@3"
        waiter = [b"idle:0@1", b"idle:4294967295@3"]
        check(row, context, [(0, 3)], 4, True, None, waiter, 1, None)
        with self.assertRaises(ValueError):
            check(row, context, [(0, 3)], 4, True, None, waiter, 2, None)

    def test_waiter(self):
        check = runpy.run_path(str(Path(__file__).with_name("check-stock-ufs-startup.py")))["check_waiters"]

        def event(us, cpu, name):
            return (f"2.{us:06} cpu={cpu:03} uic_{name} cmd=2 arg1=0x15600000 "
                    + ("ret=0" if name == "read_result" else "")).encode()

        rows = [event(0, 6, "dispatch"), event(1, 6, "sent"), event(20, 0, "reply"),
                event(22, 0, "signal"), event(23, 6, "resumed"), event(24, 0, "signalled"),
                event(137, 6, "wait_lock"), event(139, 6, "clear"), event(142, 6, "cleared"),
                b"waiter lane=1 tid=7 send_cpu=6 result_cpu=6 moved=0 count=2 omitted=0 wake:6@23 in:6@133",
                event(143, 6, "read_result")]
        check(rows, 1)
        ipi = b"ipi lane=1 mask=15 invalid=0 count=3 omitted=0 send:0@22/0 entry:1@23/0 exit:1@23/1"
        def window(edge):
            return rows[:-1] + [edge, rows[-1]]

        check(window(ipi), 1, True)
        rpm = [b"rpm lane=1 cpu=0 mask=7 invalid=0 pre=0 count=1 omitted=0 send:6@1",
               b"rpm lane=1 cpu=6 mask=7 invalid=0 pre=0 count=1 omitted=0 ipi:0@22"]
        def with_pm(lines):
            return rows[:-1] + [ipi] + lines + rows[-1:]
        check(with_pm(rpm), 1, require_rpm=True)
        with self.assertRaises(ValueError):
            check(with_pm(rpm), 1, require_first=True)
        for broken in ([], rpm[:1], rpm[::-1], rpm + rpm, [rpm[0], rpm[1].replace(b"@22", b"@24")]):
            with self.assertRaises(ValueError):
                check(with_pm(broken), 1, require_rpm=True)
        with self.assertRaises(ValueError):
            check(rows, 1, True)
        empty = b"ipi lane=1 mask=0 invalid=0 count=0 omitted=0"
        check(window(empty), 1)
        check(window(empty.replace(b"mask=0", b"mask=15")), 1, True)
        for partial in (empty, ipi.replace(b"invalid=0", b"invalid=1"),
                        b"ipi lane=1 mask=15 invalid=0 count=13 omitted=1" + 12*b" send:0@22/0"):
            check(window(partial), 1)
            with self.assertRaises(ValueError):
                check(window(partial), 1, True)
        for key, bad in ((b"lane=1", b"lane=2"), (b"mask=15", b"mask=14"), (b"count=3", b"count=2"),
                         (b"@22/0", b"@22/1"), (b"@23/1", b"@144/2"), (b"entry:1", b"entry:9"),
                         (b"@23/1", b"@23/3"), (b"@23/0", b"@21/0")):
            with self.assertRaises(ValueError):
                check(window(ipi.replace(key, bad)), 1)
        for i in range(len(rows)):
            with self.assertRaises(ValueError):
                check(rows[:i] + rows[i+1:], 1)
        for key, bad in ((b"result_cpu=6", b"result_cpu=5"), (b"omitted=0", b"omitted=1"),
                         (b"in:6@133", b"in:6@144"), (b"in:6@133", b"in:6@22"),
                         (b"wake:6", b"move:5"), (b"lane=1", b"lane=2")):
            with self.assertRaises(ValueError):
                check([row.replace(key, bad) for row in rows], 1)
        with self.assertRaises(ValueError):
            decode(FIRST + LAST, require_waiter=True)

    def test_interleaved(self):
        rows = decode(FIRST + b"unrelated log\n" + LAST + b"UFS85 1 live ...\n")
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1], b"delivery leaf=99 paired=1 closed=1")

    def test_accounting(self):
        with self.assertRaises(ValueError):
            decode(FIRST + LAST, require_accounting=True)
        pre = (b"phase lane=1 part=pre_parent duration_us=7 requested_us=1 "
               b"outside_us=2 unknown_us=4|")
        post = (b"phase lane=1 part=post_parent duration_us=9 requested_us=6 "
                b"outside_us=3 unknown_us=0 expiry_us=4 before_us=2,2,0|")
        stream = (FIRST.replace(b"uic_enter", b"uic_expired") +
                  LAST.replace(b"end 4 ", b"end 6 " + pre + post))
        self.assertEqual(len(decode(stream, require_accounting=True)), 6)
        for key, bad in ((b"duration_us=7", b"duration_us=8"), (b"uic_expired", b"uic_enter"),
                         (b"before_us=2,2,0", b"before_us=0,4,0"), (b"expiry_us=4", b"expiry_us=3"),
                         (b"unknown_us=4", b"unknown_us=-4"), (b"lane=1", b"lane=2"),
                         (b"pre_parent", b"post_parent")):
            with self.assertRaises(ValueError):
                decode(stream.replace(key, bad))

    def test_history(self):
        with self.assertRaises(ValueError):
            decode(FIRST + LAST, require_history=True)
        send = (b"uic_sent cmd=2 arg1=0x15800000 idle_state=1 "
                b"state_age_us=70 entry_age_us=70")
        pre = (b"phase lane=1 part=pre_parent idle_start=1 duration_us=114 "
               b"requested_us=94 outside_us=20 unknown_us=0|")
        post = (b"phase lane=1 part=post_parent idle_start=awake duration_us=72 "
                b"requested_us=0 outside_us=72 unknown_us=0|")
        stream = (FIRST.replace(b"uic_enter irq=99", send) +
                  LAST.replace(b"end 4 ", b"end 6 " + pre + post))
        self.assertEqual(len(decode(stream, require_history=True)), 6)
        for key, bad in ((b"entry_age_us=70", b"entry_age_us=69"),
                         (b"state_age_us=70", b"state_age_us=-1"),
                         (b"idle_start=1", b"idle_start=0"),
                         (b"idle_state=1", b"idle_state=1 idle_state=1"),
                         (b"1.000001", b"0.000001")):
            with self.assertRaises(ValueError):
                decode(stream.replace(key, bad))

    def test_invalid(self):
        for stream in (FIRST, LAST, LAST + FIRST, FIRST * 2 + LAST, FIRST + LAST * 2,
                       FIRST + LAST.replace(b"leaf=99", b"leaf=0"),
                       FIRST.replace(b"data 1", b"data 2") + LAST,
                       FIRST.replace(b"|", b"||") + LAST,
                       FIRST.replace(b"irq=99", b"x" * 871) + LAST):
            with self.assertRaises(ValueError):
                decode(stream)
        for field in (b"missed=0", b"closed=1", b"parsed=20", b"selected=1",
                      b"complete=1", b"malformed=0", b"lost=0"):
            with self.assertRaises(ValueError):
                decode(FIRST + LAST.replace(field, field + b"9"))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay bounded stock-init exec traces without touching a phone."""

from pathlib import Path
import os
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory


SOURCE = Path(__file__).with_name("stock-composer-exec-trace.c")
GOOD = """\
# tracer: nop
# entries-in-buffer/entries-written: 6/6
init-1 [000] d.... 30.100: enter: (do_execveat_common+0x0/0x2c4) filename="/system/bin/init"
init-1 [000] d..1. 30.110: exit: (__arm64_sys_execve+0x40/0x58 <- do_execveat_common) result=0
init-101 [000] d.... 31.100: enter: (do_execveat_common+0x0/0x2c4) filename="/system/bin/init"
init-101 [000] d.... 31.101: interpreter_enter: (open_exec+0x0/0x40) filename="/system/bin/bootstrap/linker64"
init-101 [000] d..1. 31.102: interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=-2
init-101 [000] d..1. 31.110: exit: (__arm64_sys_execve+0x40/0x58 <- do_execveat_common) result=-2
"""

SERVICE = """\
# tracer: nop
# entries-in-buffer/entries-written: 6/6
init-102 [000] d.... 36.100: enter: (do_execveat_common+0x0/0x2c4) filename="/system/bin/servicemanager"
init-102 [000] d.... 36.100: main_enter: (alloc_bprm+0x0/0x40) filename="/system/bin/servicemanager"
init-102 [000] d..1. 36.100: main_exit: (do_execveat_common+0x40/0x58 <- alloc_bprm) result=0xffff800012340000
init-102 [000] d.... 36.101: interpreter_enter: (open_exec+0x0/0x40) filename="/system/bin/bootstrap/linker64"
init-102 [000] d..1. 36.102: interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=-13
init-102 [000] d..1. 36.110: exit: (__arm64_sys_execve+0x40/0x58 <- do_execveat_common) result=-13
"""

MAIN_DENIED = """\
# tracer: nop
# entries-in-buffer/entries-written: 4/4
init-103 [000] d.... 36.100: enter: (do_execveat_common+0x0/0x2c4) filename="/system/bin/servicemanager"
init-103 [000] d.... 36.101: main_enter: (alloc_bprm+0x0/0x40) filename="/system/bin/servicemanager"
init-103 [000] d..1. 36.102: main_exit: (do_execveat_common+0x40/0x58 <- alloc_bprm) result=-13
init-103 [000] d..1. 36.110: exit: (__arm64_sys_execve+0x40/0x58 <- do_execveat_common) result=-13
"""


def replay(binary, directory, name, content):
    path = directory / name
    path.write_text(content)
    return subprocess.run([binary, "replay", path], capture_output=True, text=True)


def main():
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        binary = directory / "collector"
        prebuilt = os.environ.get("TRACE_REPLAY_BINARY")
        if prebuilt:
            shutil.copyfile(prebuilt, binary)
            binary.chmod(0o700)
        else:
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                            "-DTRACE_REPLAY", SOURCE, "-o", binary], check=True)

        attr = directory / "current"

        def attr_replay():
            return subprocess.run([binary, "attr-replay", attr], check=True,
                                  capture_output=True, text=True).stdout.strip()

        assert "open=errno" in attr_replay()
        attr.symlink_to("missing")
        assert re.search(r"open=errno[1-9][0-9]*", attr_replay())  # ELOOP; value is libc-dependent
        attr.unlink()
        for value in [b"u:r:init:s0\0", b"u:r:vendor_init:s0\n", b"u:r:init:s0"]:
            attr.write_bytes(value)
            assert attr_replay().endswith("source=" + value.rstrip(b"\0\n").decode())
        for value in [b"", b"private", b"u:r:init:s0\0private", b"u:r:init:s0\nprivate", b"x" * 80]:
            attr.write_bytes(value)
            result = attr_replay()
            assert result.endswith("source=unknown") and "private" not in result
        attr.unlink()
        attr.mkdir()
        assert "read=errno" in attr_replay()

        def binder_replay(events, lost=0, mode="binder-replay"):
            path = directory / "binder"
            path.write_text(
                f"# entries-in-buffer/entries-written: {len(events)}/{len(events)+lost}\n"
                + "".join(f"  drm-hwc-427   [001] ....1 38.43625{i%10}: {event}\n"
                          for i, event in enumerate(events)))
            return subprocess.run([binary, mode, path], check=True,
                                  capture_output=True, text=True).stdout

        ping = "vendor_ping: (0x82f44) handle=0 code=1599098439"
        events = ['vendor_open: (0x6effc) driver="/dev/vndbinder"',
                  'vendor_fd: (0x6f000) fd=8', 'color_call: (0x4ac28)', ping,
                  'color_return: (0x4ac2c)', 'system_open: (0x7a280) driver="/dev/binder"',
                  'system_fd: (0x7a284) fd=9', ping.replace("vendor", "system").replace("82f44", "90b84")]
        result = binder_replay(events)
        assert "Binder hits=8 written=8 reported=8 complete=1" in result, result
        assert "tid=427 mono=38.436253 vendor_ping" in result
        assert "vendor_open driver=/dev/vndbinder" in result
        assert "system_open driver=/dev/binder" in result and "system_ping" in result
        fallback = binder_replay([events[0].replace("vndbinder", "binder"), events[1], ping])
        assert "vendor_open driver=/dev/binder" in fallback and "vendor_ping" in fallback
        assert "vendor_fd fd=-1" in binder_replay(["vendor_fd: (0x6f000) fd=-1"])
        assert "complete=0" in binder_replay(events, lost=1)
        assert "reported=256 complete=0" in binder_replay([ping] * 257)
        for bad in [ping.replace("handle=0", "handle=1"), ping.replace("1599098439", "2"),
                    events[0].replace("/dev/vndbinder", "private"), "LOST EVENTS",
                    "vendor_open: (0x6effc) driver=(fault)", "unknown: (0x1234)"]:
            result = binder_replay([bad])
            assert "reported=0 complete=0" in result and "private" not in result, result

        register = 'ctx_register: (binder_ioctl_set_ctx_mgr+0xf8/0x120) ctx="binder" rc=0'
        empty = 'ctx_empty: (binder_transaction+0x4fc4/0x6000) ctx="vndbinder" handle=0 code=1599098439'
        lookup = empty.replace("ctx_empty", "ctx_lookup").replace("4fc4", "2350") + " result=0"
        assert "reported=151 complete=1" in binder_replay([register] + [ping, empty] * 75)
        result = binder_replay([register, register.replace('"binder" rc=0', '"hwbinder" rc=-16'),
                                ping, empty, lookup, lookup.replace("result=0", "result=29189")])
        assert "reported=6 complete=1" in result and "ctx_register ctx=hwbinder rc=-16" in result
        assert "tid=427 mono=38.436253 ctx_empty ctx=vndbinder" in result
        assert "ctx_lookup ctx=vndbinder result=29189" in result and "0x" not in result
        for bad in [empty.replace("vndbinder", "private"), empty.replace("handle=0", "handle=1"),
                    empty.replace("1599098439", "2"), lookup + " private", lookup + "1",
                    register + "1", register.replace("rc=0", "rc=-4096"), empty.replace("empty", "other")]:
            result = binder_replay([bad])
            assert "reported=0 complete=0" in result and "private" not in result, result

        vendor = register.replace('"binder"', '"vndbinder"')
        def gate(rows, lost=0):
            return binder_replay(rows, lost, "gate-replay").strip()

        assert gate([register, events[0], events[1], vendor]) == "ready"
        assert gate([register, vendor], lost=1) == "blocked"
        for rows in ([register], [vendor], [vendor, register], [register, vendor, vendor],
                     [register, vendor.replace("rc=0", "rc=-16")],
                     [register, vendor, events[2]], [register, vendor, "LOST EVENTS"]):
            assert gate(rows) == "blocked"

        # D1 startup probes share the bounded Binder ring. A trace can be
        # complete even when the observed operation returned an error.
        startup = [
            "hal_init: (0x1069a8)", "color_add: (0x4ac88)",
            "color_added: (0x4ac8c) rc=0", "color_check: (0x4ace0)",
            "color_found: (0x4acec)", "color_status: (0x4ad3c) rc=0",
            "hal_plugin: (0x155b2c)", "hal_loader: (0x9eb84) rc=0",
            "hal_device: (0x106d58)", "hal_initialized: (0x1069ac) rc=0",
            "hal_publish: (0x106ab0)", "hal_published: (0x106ab4) rc=0",
            "hal_join: (0x106bd0)", "client_create: (0xf5224)", "client_ok: (0xf5630)",
        ]
        failures = [
            "color_added: (0x4ac8c) rc=-13", "color_missing: (0x4ad08)",
            "color_status: (0x4ad3c) rc=-2147483648", "hal_no_device: (0x1072e0)",
            "hal_initialized: (0x1069ac) rc=-12", "hal_published: (0x106ab4) rc=-1",
            "client_error_a: (0xf5440) rc=6", "client_error_b: (0xf5564) rc=6",
        ]
        # These library sites are shared. They may also fire before the
        # graphics gate, so retain the thread ID and do not infer a caller.
        manager = [
            "ndk_manager: (0x23a74)", "sm_once: (0x64080)",
            "sm_installed: (0x74cd8) rc=1", "sm_wait_enter: (0x74d00)",
            "sm_wait_done: (0x74da4)", "sm_recheck: (0x74de4) rc=1",
            "sm_access: (0x74b4c) rc=0", "sm_process: (0x74b94)",
            "sm_driver_access: (0x7a168) rc=0", "sm_atfork: (0x7a1a0)",
            "sm_atfork_done: (0x7a1a4) rc=0", "sm_lock: (0x7a1b0)",
            "sm_locked: (0x7a1b4)", "sm_process_done: (0x74b98)",
            "sm_context: (0x74e40)", "sm_resolved: (0x64084)",
            "ndk_acquired: (0x23a78)", "ndk_add: (0x23ab8)",
            "ndk_added: (0x23abc) rc=0",
        ]
        properties = [
            "prop_stat: (0x7950c) rc=0", "prop_access: (0x79534) rc=0",
            "prop_metadata: (0x786a0) rc=1", "prop_nodes: (0x786ac) rc=1",
            "prop_serialized: (0x78744) rc=1", "prop_contexts: (0x7947c) rc=1",
            "prop_init: (0x8a454) rc=0",
        ]
        unavailable = ["prop_stat: (0x7950c) rc=-1", "prop_contexts: (0x7947c) rc=0",
                       "prop_init: (0x8a454) rc=-1"]
        rpc = ["sm_recheck: (0x74de4) rc=1", "sm_access: (0x74b4c) rc=-1",
               "sm_rpc: (0xa2f0c)", "sm_connected: (0xa2f10) rc=-2",
               "sm_retry: (0x7509c)"] * 12
        directory_row = "prop_dir: (0x79524) dev=42 ino=501 mode=16832 uid=0 gid=0"
        assert gate([*properties, register, directory_row, *properties, vendor]) == "ready"
        for bits in (0o700, 0o711, 0o755):
            row = directory_row.replace("16832", str(0o40000 | bits))
            result = binder_replay([row])
            assert f"prop_dir dev=42 ino=501 mode={bits:04o} uid=0 gid=0" in result
            assert "complete=1" in result
        for bad in ("ino=0", "ino=(fault)", "mode=33188", "uid=-1",
                    "gid=4294967296", "dev=18446744073709551616"):
            key = bad.split("=")[0]
            row = " ".join(bad if part.startswith(key + "=") else part
                           for part in directory_row.split())
            assert "complete=0" in binder_replay([row])
        assert "complete=0" in binder_replay([directory_row + " extra"])
        assert gate([register, vendor, *properties, startup[0]]) == "blocked"
        assert "complete=0" in binder_replay(rpc, lost=1, mode="retry-replay")
        assert "BinderRetry hits=60 written=60 reported=60 complete=1" in binder_replay(
            rpc, mode="retry-replay")
        # A saturated retry instance cannot consume the startup export budget.
        burst = binder_replay(rpc * 1280 + rpc[:21], mode="retry-replay")
        assert "written=76821 reported=64 complete=0" in burst
        assert burst.count("BinderRetry tid=") == 64
        result = binder_replay(properties + startup)
        assert "hal_published rc=0" in result and "complete=1" in result
        for sequence in (startup, failures, manager, properties, unavailable, rpc,
                         ["ndk_added: (0x23abc) rc=-13"]):
            result = binder_replay(sequence)
            assert f"reported={len(sequence)} complete=1" in result and "0x" not in result
            for event in sequence:
                name, args = event.split(": ")
                assert " " + name + args.split(")")[1] in result
        assert "complete=0" in binder_replay(startup, lost=1)
        for early in (startup[0], startup[1], startup[-1]):
            assert gate([register, vendor, early]) == "blocked"
        for bad in ("prop_init: (0x8a454) rc=1", "prop_stat: (0x7950c) rc=-2",
                    "prop_metadata: (0x786a0) rc=2", "prop_access: (0x79534) rc=0 private",
                    "sm_wait: (0x74d58)", "sm_ready: (0x74d5c) rc=0", "sm_timeout: (0x74f94)",
                    "sm_wait_done: (0x74da4) rc=1", "sm_recheck: (0x74de4) rc=-1",
                    "sm_installed: (0x74cd8) rc=1 private", "sm_rpc: (0xa2f0c) rc=0",
                    "ndk_added: (0x23abc) rc=2147483648", "sm_access: (0x74b4c)",
                    "client_ok: (0xf5630) private", "color_status: (0x4ad3c)",
                    "hal_plugin: (0x155b2c) rc=1", "hal_fake: (0x11000)",
                    "hal_loader: (0x9eb84) rc=2147483648",
                    "color_added: (0x4ac8c) rc=-2147483649",
                    "hal_published: (0x106ab4) rc=0 private"):
            result = binder_replay([bad])
            assert "complete=0" in result and "private" not in result

        def profile(text):
            path = directory / "profile-binder"
            path.write_text(text)
            return subprocess.run([binary, "binder-profile", path], check=True,
                                  capture_output=True, text=True).stdout.strip()

        good = "other_probe 1 4\nctx_register 1 0\nctx_lookup 81 0\nctx_empty 0 0\n"
        assert profile(good) == "intact"
        for bad in [good + good, good[:-1], good.split("ctx_empty")[0],
                    good.replace("81 0", "81 1"), good.replace("register 1", "register 0")]:
            assert profile(bad) == "incomplete"

        # A separate fatal buffer remains readable even when the exec trace
        # overflows. Do not copy other processes or priorities into kmsg.
        fatal_trace = directory / "fatal-trace"
        fatal_trace.write_text(
            '# tracer: nop\n# entries-in-buffer/entries-written: 3/3\n'
            'surfaceflinger-11021 [000] d.... 39.100: fatal_log: '
            '(0x9c60) comm="surfaceflinger" prio=7 msg="Display initialization failed"\n'
            'RenderEngine-11017 [000] d.... 39.100: fatal_log: '
            '(0x9c60) comm="RenderEngine" prio=7 msg="Render setup failed"\n'
            'other-11022 [000] d.... 39.101: fatal_log: '
            '(0x9c60) comm="other" prio=7 msg="private unrelated text"\n'
        )
        fatal = subprocess.run([binary, "fatal-replay", fatal_trace],
                               capture_output=True, text=True)
        assert fatal.returncode == 0, fatal.stderr
        assert "Display initialization failed" in fatal.stdout
        assert "Render setup failed" in fatal.stdout
        assert "private unrelated text" not in fatal.stdout
        assert "hits=2 reported=2 complete=0" in fatal.stdout
        fatal_trace.write_text(fatal_trace.read_text().split("other-11022")[0].replace("3/3", "2/2"))
        valid = subprocess.run([binary, "fatal-replay", fatal_trace],
                               capture_output=True, text=True)
        assert "hits=2 reported=2 complete=1" in valid.stdout
        fatal_trace.write_text(fatal_trace.read_text().replace("2/2", "1/2"))
        incomplete = subprocess.run([binary, "fatal-replay", fatal_trace],
                                    capture_output=True, text=True)
        assert incomplete.returncode == 0
        assert "complete=0" in incomplete.stdout

        # Vendor-register probes expose the parsed EGL key/value pairs
        # before each null return. Keep events ordered and tied to the task.
        egl_trace = directory / "egl-trace"
        egl_trace.write_text(
            '# tracer: nop\n# entries-in-buffer/entries-written: 8/8\n'
            'RenderEngine-11017 [000] d.... 39.100: context_attribute: '
            '(0x33628) comm="RenderEngine" key=0x3098 val=0x3\n'
            'RenderEngine-11017 [000] d.... 39.100: context_api: '
            '(0x336f4) comm="RenderEngine" key=0x3098 mode=0x2\n'
            'RenderEngine-11017 [000] d.... 39.101: bad_attr_33ab0: '
            '(0x33ab0) comm="RenderEngine"\n'
            'RenderEngine-11017 [000] d.... 39.101: context_failure: '
            '(0x3445c) comm="RenderEngine" err=0x3004\n'
            'RenderEngine-11017 [000] d.... 39.101: context_attribute: '
            '(0x33628) comm="RenderEngine" key=0x3100 val=0x3101\n'
            'RenderEngine-11017 [000] d.... 39.102: variant_result: '
            '(0x33b9c) comm="RenderEngine" result=0x3004\n'
            'RenderEngine-11017 [000] d.... 39.102: context_failure: '
            '(0x3445c) comm="RenderEngine" err=0x3004\n'
            'RenderEngine-11017 [000] d.... 39.103: fatal_log: '
            '(0x9c60) comm="RenderEngine" prio=6 msg="EGL rejected"\n'
        )
        egl = subprocess.run([binary, "egl-replay", egl_trace],
                             capture_output=True, text=True)
        assert egl.returncode == 0, egl.stderr
        assert "attribute tid=11017 key=0x3098 value=0x0003" in egl.stdout
        assert "attribute tid=11017 key=0x3100 value=0x3101" in egl.stdout
        assert "null-return tid=11017 status=0x3004" in egl.stdout
        assert "attribute hits=2 reported=2 complete=1" in egl.stdout
        assert "failure hits=2 reported=2 complete=1" in egl.stdout
        assert "api-mode tid=11017 key=0x3098 mode=2" in egl.stdout
        assert "bad-attribute branch tid=11017 site=0x33ab0" in egl.stdout
        assert "variant-result tid=11017 status=0x3004" in egl.stdout
        assert "bad-attribute branch hits=1 reported=1 complete=1" in egl.stdout
        egl_trace.write_text(egl_trace.read_text().replace('bad_attr_33ab0:', 'bad_attr_33ba0:'))
        invalid_site = subprocess.run([binary, "egl-replay", egl_trace],
                                      capture_output=True, text=True)
        assert invalid_site.returncode == 0
        assert "bad-attribute branch hits=0 reported=0 complete=0" in invalid_site.stdout
        egl_trace.write_text(egl_trace.read_text().replace('bad_attr_33ba0:', 'bad_attr_33ab0:'))
        egl_trace.write_text(egl_trace.read_text().replace('key=0x3100', 'key=oops'))
        malformed_egl = subprocess.run([binary, "egl-replay", egl_trace],
                                       capture_output=True, text=True)
        assert malformed_egl.returncode == 0
        assert "attribute hits=1 reported=1 complete=0" in malformed_egl.stdout

        # A logdr seqpacket has a fixed logger_entry header followed by
        # priority, tag and text. Malformed lengths and tags must not enter
        # the private diagnostic log.
        payload = b"\x07libc\x00Fatal signal 6 (SIGABRT)\x00"
        header = struct.pack("<HHiIIIII", len(payload), 28, 11025, 11025,
                             1, 0, 4, 1000)
        packet = directory / "logd-packet"
        packet.write_bytes(header + payload)
        valid_log = subprocess.run([binary, "log-replay", packet],
                                   capture_output=True, text=True)
        assert valid_log.returncode == 0, valid_log.stderr
        assert "tag=libc msg=Fatal signal 6 (SIGABRT)" in valid_log.stdout
        packet.write_bytes(struct.pack("<HHiIIIII", len(payload) - 1, 28,
                                       11025, 11025, 1, 0, 4, 1000) + payload)
        malformed = subprocess.run([binary, "log-replay", packet],
                                   capture_output=True, text=True)
        assert malformed.returncode != 0 and not malformed.stdout
        unrelated_payload = b"\x07other\x00Fatal signal 6 (SIGABRT)\x00"
        packet.write_bytes(struct.pack("<HHiIIIII", len(unrelated_payload), 28,
                                       11025, 11025, 1, 0, 4, 1000) + unrelated_payload)
        unrelated = subprocess.run([binary, "log-replay", packet],
                                   capture_output=True, text=True)
        assert unrelated.returncode != 0 and not unrelated.stdout

        good = replay(binary, directory, "good", GOOD)
        assert good.returncode == 0, good.stderr
        assert "first failed init exec tid=101 path=/system/bin/init ret=-2" in good.stdout
        assert "first failed stock-init exec tid=101 path=/system/bin/init ret=-2" in good.stdout
        assert "stock-init interpreter open path=/system/bin/bootstrap/linker64 errno=-2" in good.stdout
        assert "first failed init interpreter open path=/system/bin/bootstrap/linker64 errno=-2" in good.stdout
        assert "argv" not in good.stdout and "envp" not in good.stdout

        service = replay(binary, directory, "service", SERVICE)
        assert service.returncode == 0, service.stderr
        assert "first failed init exec tid=102 path=/system/bin/servicemanager ret=-13" in service.stdout
        assert "first failed init executable open path=/system/bin/servicemanager result=bprm" in service.stdout
        assert "first failed init interpreter open path=/system/bin/bootstrap/linker64 errno=-13" in service.stdout

        security_stages = SERVICE.replace(
            "# entries-in-buffer/entries-written: 6/6",
            "# entries-in-buffer/entries-written: 9/9").replace(
            "init-102 [000] d.... 36.101: interpreter_enter:",
            "init-102 [000] d..1. 36.100: creds_result: result=0\n"
            "init-102 [000] d..1. 36.100: check_result: result=0\n"
            "init-102 [000] d..1. 36.100: file_creds_result: result=-13\n"
            "init-102 [000] d.... 36.101: interpreter_enter:")
        staged = replay(binary, directory, "security-stages", security_stages)
        assert staged.returncode == 0, staged.stderr
        assert "security returns creds_for_exec=1/0 check=1/0 creds_from_file=1/-13" in staged.stdout

        early_security = MAIN_DENIED.replace(
            "# entries-in-buffer/entries-written: 4/4",
            "# entries-in-buffer/entries-written: 5/5").replace(
            "result=-13\ninit-103 [000] d..1. 36.110: exit:",
            "result=0xffff800012340000\n"
            "init-103 [000] d..1. 36.105: creds_result: result=-13\n"
            "init-103 [000] d..1. 36.110: exit:")
        early = replay(binary, directory, "early-security", early_security)
        assert early.returncode == 0, early.stderr
        assert "security returns creds_for_exec=1/-13 check=0/0 creds_from_file=0/0" in early.stdout

        # Correlate only the first failed service exec; a denied AVC within
        # its SELinux hook must remain distinct from earlier init activity.
        denied_lsm = early_security.replace(
            "# entries-in-buffer/entries-written: 5/5",
            "# entries-in-buffer/entries-written: 9/9").replace(
            "init-103 [000] d..1. 36.105: creds_result:",
            "init-103 [000] d..1. 36.102: transition_result: result=0\n"
            "init-103 [000] d..1. 36.103: nnp_result: result=0\n"
            "init-103 [000] d..1. 36.104: avc_result: result=-13\n"
            "init-103 [000] d..1. 36.104: selinux_result: result=-13\n"
            "init-103 [000] d..1. 36.105: creds_result:")
        lsm = replay(binary, directory, "denied-lsm", denied_lsm)
        assert lsm.returncode == 0, lsm.stderr
        assert "SELinux returns hook=1/-13 transition=1/0 nnp_nosuid=1/0 avc=1/-13" in lsm.stdout
        assert "0xffff800012340000" not in lsm.stdout

        # The parent computes a service context before forking. Preserve
        # its recent numeric inputs separately from the child exec lookup.
        transition = """\
# tracer: nop
# entries-in-buffer/entries-written: 13/13
kworker-45 [000] d.... 36.080: sid_context: context="u:object_r:unexpected_file:s0" sid=29 result=0
init-1 [000] d.... 36.088: parent_context: context="u:r:init:s0"
init-1 [000] d.... 36.089: parent_context: context="u:object_r:logd_exec:s0"
init-1 [000] d.... 36.090: parent_transition: ssid=0x63 tsid=0x1e tclass=0x2
init-1 [000] d.... 36.097: parent_context: context="u:r:init:s0"
init-1 [000] d.... 36.098: parent_context: context="u:object_r:servicemanager_exec:s0"
init-1 [000] d.... 36.099: parent_transition: ssid=0x63 tsid=0x1d tclass=0x2
init-103 [000] d.... 36.100: enter: filename="/system/bin/servicemanager"
init-103 [000] d.... 36.101: main_enter: filename="/system/bin/servicemanager"
init-103 [000] d..1. 36.102: main_exit: result=0xffff800012340000
init-103 [000] d.... 36.103: kernel_transition: ssid=0x63 tsid=0x1d tclass=0x2
init-103 [000] d..1. 36.104: transition_result: result=0
init-103 [000] d..1. 36.110: exit: result=-13
"""
        sid = replay(binary, directory, "transition", transition)
        assert sid.returncode == 0, sid.stderr
        assert "default transition count=1 ssid=99 tsid=29 tclass=2 paired=1" in sid.stdout
        assert "preceding PID1 transition queries=2" in sid.stdout
        assert "preceding PID1 query 1 ssid=99 tsid=30 tclass=2" in sid.stdout
        assert "preceding PID1 query 2 ssid=99 tsid=29 tclass=2" in sid.stdout
        assert "preceding PID1 context 1 source=u:r:init:s0 target=u:object_r:logd_exec:s0" in sid.stdout
        assert "preceding PID1 context 2 source=u:r:init:s0 target=u:object_r:servicemanager_exec:s0" in sid.stdout
        assert "SID 29 conversion count=1 context=u:object_r:unexpected_file:s0 consistent=1" in sid.stdout

        # A sidtab insertion can assign SID 29 without going through the
        # string conversion hook. Keep its numeric policy IDs separate.
        sidtab_trace = transition.replace(
            "# entries-in-buffer/entries-written: 13/13",
            "# entries-in-buffer/entries-written: 14/14").replace(
            'init-1 [000] d.... 36.088: parent_context:',
            'kworker-45 [000] d..1. 36.081: sidtab_context: '
            'user=1 role=2 type=327 len=0 sid=29 result=0\n'
            'init-1 [000] d.... 36.088: parent_context:')
        sidtab = replay(binary, directory, "sidtab-ids", sidtab_trace)
        assert sidtab.returncode == 0, sidtab.stderr
        assert "SID 29 sidtab count=1 user=1 role=2 type=327 len=0 consistent=1" in sidtab.stdout
        assert "tid=45 single_tid=1 first_failed_tid_match=0" in sidtab.stdout

        # A known parent-side file SID can cross-check the numeric policy
        # layout, while the SID 29 TID shows whether the lookup was in the
        # same child as the failing executable open.
        sidtab_correlated = transition.replace(
            "# entries-in-buffer/entries-written: 13/13",
            "# entries-in-buffer/entries-written: 15/15").replace(
            'init-103 [000] d.... 36.100: enter:',
            'init-1 [000] d..1. 36.099: sidtab_context: '
            'user=1 role=1 type=1571 len=0 sid=618 result=0\n'
            'init-103 [000] d.... 36.100: enter:').replace(
            'init-103 [000] d.... 36.103: kernel_transition:',
            'init-103 [000] d..1. 36.102: sidtab_context: '
            'user=1 role=1 type=341 len=0 sid=29 result=0\n'
            'init-103 [000] d.... 36.103: kernel_transition:')
        correlated = replay(binary, directory, "sidtab-correlated", sidtab_correlated)
        assert correlated.returncode == 0, correlated.stderr
        assert "SID 29 sidtab count=1 user=1 role=1 type=341 len=0 consistent=1 tid=103 single_tid=1 first_failed_tid_match=1" in correlated.stdout
        assert "SID 618 sidtab count=1 user=1 role=1 type=1571 len=0 consistent=1 tid=1 single_tid=1 first_failed_tid_match=0" in correlated.stdout

        setns_trace = sidtab_correlated.replace(
            "# entries-in-buffer/entries-written: 15/15",
            "# entries-in-buffer/entries-written: 21/21").replace(
            'init-103 [000] d.... 36.100: enter:',
            'init-102 [000] d..1. 36.098: setns_enter: fd=5 nstype=131072\n'
            'init-102 [000] d..1. 36.098: ns_switch: before=100 after=100\n'
            'init-102 [000] d..1. 36.099: setns_result: result=0\n'
            'init-103 [000] d..1. 36.098: setns_enter: fd=6 nstype=131072\n'
            'init-103 [000] d..1. 36.098: ns_switch: before=100 after=101\n'
            'init-103 [000] d..1. 36.099: setns_result: result=0\n'
            'init-103 [000] d.... 36.100: enter:')
        setns = replay(binary, directory, "setns-correlated", setns_trace)
        assert setns.returncode == 0, setns.stderr
        assert "first failed init pre-exec setns calls=1 first_fd=6 first_nstype=0x20000 first_result=0 mount_switch=1" in setns.stdout
        assert "first failed init namespace before=100 after=101 switch_count=1 switch_seen=0 available=1 changed=1" in setns.stdout
        unspecified_type = setns_trace.replace(
            'init-103 [000] d..1. 36.098: setns_enter: fd=6 nstype=131072',
            'init-103 [000] d..1. 36.098: setns_enter: fd=6 nstype=0')
        unspecified = replay(binary, directory, "setns-unspecified-type", unspecified_type)
        assert unspecified.returncode == 0, unspecified.stderr
        assert "first_nstype=0x0 first_result=0 mount_switch=0" in unspecified.stdout
        same_namespace = setns_trace.replace('ns_switch: before=100 after=101', 'ns_switch: before=100 after=100')
        same = replay(binary, directory, "setns-same-namespace", same_namespace)
        assert same.returncode == 0, same.stderr
        assert "first failed init namespace before=100 after=100 switch_count=1 switch_seen=0 available=1 changed=0" in same.stdout
        no_switch = setns_trace.replace(
            "# entries-in-buffer/entries-written: 21/21",
            "# entries-in-buffer/entries-written: 20/20").replace(
            'init-103 [000] d..1. 36.098: ns_switch: before=100 after=101\n', '')
        missing = replay(binary, directory, "setns-no-switch", no_switch)
        assert missing.returncode == 0, missing.stderr
        assert "first failed init namespace before=0 after=0 switch_count=0 switch_seen=0 available=0 changed=0" in missing.stdout
        duplicate_switch = setns_trace.replace(
            "# entries-in-buffer/entries-written: 21/21",
            "# entries-in-buffer/entries-written: 22/22").replace(
            'init-103 [000] d..1. 36.099: setns_result: result=0\n',
            'init-103 [000] d..1. 36.098: ns_switch: before=101 after=102\n'
            'init-103 [000] d..1. 36.099: setns_result: result=0\n')
        duplicate = replay(binary, directory, "setns-ambiguous-switch", duplicate_switch)
        assert duplicate.returncode == 0, duplicate.stderr
        assert "first failed init namespace before=100 after=101 switch_count=2 switch_seen=0 available=0 changed=0" in duplicate.stdout
        raw_switch_trace = setns_trace.replace(
            "# entries-in-buffer/entries-written: 21/21",
            "# entries-in-buffer/entries-written: 22/22").replace(
            'init-103 [000] d..1. 36.098: ns_switch: before=100 after=101\n',
            'init-103 [000] d..1. 36.098: ns_switch_seen: (switch_task_namespaces+0x0/0x80)\n'
            'init-103 [000] d..1. 36.098: ns_switch: before=100 after=101\n')
        raw_switch = replay(binary, directory, "setns-raw-switch", raw_switch_trace)
        assert raw_switch.returncode == 0, raw_switch.stderr
        assert "first failed init namespace before=100 after=101 switch_count=1 switch_seen=1 available=1 changed=1" in raw_switch.stdout
        file_trace = setns_trace.replace(
            "# entries-in-buffer/entries-written: 21/21",
            "# entries-in-buffer/entries-written: 24/24").replace(
            'init-103 [000] d.... 36.103: kernel_transition:',
            'init-102 [000] d.... 36.102: creds_file: dev=0x4 ino=20 magic=0x1021994 size=120680\n'
            'init-103 [000] d.... 36.102: creds_file: dev=0x7 ino=341 magic=0xe0f5e1e2 size=137144\n'
            'init-103 [000] d.... 36.102: creds_mount: id=16 ns=4026531840\n'
            'init-103 [000] d.... 36.103: kernel_transition:')
        file_sample = replay(binary, directory, "child-executable-identity", file_trace)
        assert file_sample.returncode == 0, file_sample.stderr
        assert "first failed init executable identity samples=1 consistent=1 dev=0x7 ino=341 fs_magic=0xe0f5e1e2 size=137144" in file_sample.stdout
        assert "first failed init executable mount samples=1 available=1 id=16 namespace=4026531840" in file_sample.stdout
        file_conflict_trace = file_trace.replace(
            "# entries-in-buffer/entries-written: 24/24",
            "# entries-in-buffer/entries-written: 25/25").replace(
            'init-103 [000] d.... 36.103: kernel_transition:',
            'init-103 [000] d.... 36.102: creds_file: dev=0x8 ino=342 magic=0xe0f5e1e2 size=137145\n'
            'init-103 [000] d.... 36.103: kernel_transition:')
        file_conflict = replay(binary, directory, "child-executable-conflict", file_conflict_trace)
        assert file_conflict.returncode == 0, file_conflict.stderr
        assert "first failed init executable identity samples=2 consistent=0 dev=0x0 ino=0 fs_magic=0x0 size=0" in file_conflict.stdout
        missing_mount_trace = file_trace.replace(
            "# entries-in-buffer/entries-written: 24/24",
            "# entries-in-buffer/entries-written: 23/23").replace(
            'init-103 [000] d.... 36.102: creds_mount: id=16 ns=4026531840\n', '')
        missing_mount = replay(binary, directory, "child-mount-unavailable", missing_mount_trace)
        assert missing_mount.returncode == 0, missing_mount.stderr
        assert "first failed init executable mount samples=0 available=0 id=0 namespace=0" in missing_mount.stdout
        late_setns_trace = setns_trace.replace(
            "# entries-in-buffer/entries-written: 21/21",
            "# entries-in-buffer/entries-written: 23/23").replace(
            'init-103 [000] d..1. 36.110: exit:',
            'init-103 [000] d..1. 36.108: setns_enter: fd=7 nstype=0\n'
            'init-103 [000] d..1. 36.109: setns_result: result=-22\n'
            'init-103 [000] d..1. 36.110: exit:')
        late_setns = replay(binary, directory, "setns-after-enter", late_setns_trace)
        assert late_setns.returncode == 0, late_setns.stderr
        assert "first failed init pre-exec setns calls=1 first_fd=6 first_nstype=0x20000 first_result=0 mount_switch=1" in late_setns.stdout

        sidtab_conflict = sidtab_trace.replace(
            "# entries-in-buffer/entries-written: 14/14",
            "# entries-in-buffer/entries-written: 15/15").replace(
            'init-1 [000] d.... 36.088: parent_context:',
            'kworker-45 [000] d..1. 36.082: sidtab_context: '
            'user=1 role=2 type=328 len=0 sid=29 result=0\n'
            'init-1 [000] d.... 36.088: parent_context:')
        conflict = replay(binary, directory, "sidtab-conflict", sidtab_conflict)
        assert conflict.returncode == 0, conflict.stderr
        assert "SID 29 sidtab count=2 user=0 role=0 type=0 len=0 consistent=0" in conflict.stdout

        conflicting = transition.replace(
            "# entries-in-buffer/entries-written: 13/13",
            "# entries-in-buffer/entries-written: 14/14").replace(
            'init-1 [000] d.... 36.088: parent_context:',
            'kworker-45 [000] d.... 36.081: sid_context: context="u:object_r:other_file:s0" sid=29 result=0\n'
            'init-1 [000] d.... 36.088: parent_context:')
        mismatch = replay(binary, directory, "conflicting-sid29", conflicting)
        assert mismatch.returncode == 0, mismatch.stderr
        assert "SID 29 conversion count=2 context=unavailable consistent=0" in mismatch.stdout

        # A query without two immediately preceding conversions remains
        # unattributed; do not carry the earlier service's context forward.
        partial = transition.replace(
            "# entries-in-buffer/entries-written: 13/13",
            "# entries-in-buffer/entries-written: 12/12").replace(
            'init-1 [000] d.... 36.098: parent_context: context="u:object_r:servicemanager_exec:s0"\n', "")
        unmatched = replay(binary, directory, "partial-parent-context", partial)
        assert unmatched.returncode == 0, unmatched.stderr
        assert "preceding PID1 context 2 source=unavailable target=unavailable" in unmatched.stdout

        # A fifth query evicts the oldest slot. The reused slot must not
        # inherit its earlier context if the new query has none.
        prefix = "".join(
            f'init-1 [000] d.... 36.{i:03d}: parent_context: context="u:r:init:s0"\n'
            f'init-1 [000] d.... 36.{i:03d}: parent_context: context="u:object_r:service_{i}_exec:s0"\n'
            f'init-1 [000] d.... 36.{i:03d}: parent_transition: ssid=0x63 tsid=0x{i + 30:x} tclass=0x2\n'
            for i in range(4)
        )
        rollover = (
            "# tracer: nop\n# entries-in-buffer/entries-written: 15/15\n" + prefix +
            "init-1 [000] d.... 36.090: parent_transition: ssid=0x63 tsid=0x40 tclass=0x2\n"
            'init-103 [000] d.... 36.100: enter: filename="/system/bin/servicemanager"\n'
            'init-103 [000] d..1. 36.110: exit: result=-13\n')
        reused = replay(binary, directory, "parent-window-rollover", rollover)
        assert reused.returncode == 0, reused.stderr
        assert "preceding PID1 context 4 source=unavailable target=unavailable" in reused.stdout

        # A successful transition check followed by a denied entrypoint
        # check must retain both numeric AVC tuples and their return order.
        paired = denied_lsm.replace(
            "# entries-in-buffer/entries-written: 9/9",
            "# entries-in-buffer/entries-written: 12/12").replace(
            "init-103 [000] d..1. 36.104: avc_result: result=-13",
            "init-103 [000] d.... 36.104: avc_args: ssid=0x00000001 tsid=0x00000002 tclass=0x0003 requested=0x00000004\n"
            "init-103 [000] d..1. 36.104: avc_result: result=0\n"
            "init-103 [000] d.... 36.104: avc_args: ssid=0x00000002 tsid=0x00000003 tclass=0x0004 requested=0x00000008\n"
            "init-103 [000] d..1. 36.104: avc_result: result=-13")
        avc = replay(binary, directory, "paired-avc", paired)
        assert avc.returncode == 0, avc.stderr
        assert "first failed init AVC calls=2 complete=1 overflow=0" in avc.stdout
        assert "first failed init AVC 1 ssid=1 tsid=2 tclass=3 requested=0x00000004 result=0" in avc.stdout
        assert "first failed init AVC 2 ssid=2 tsid=3 tclass=4 requested=0x00000008 result=-13" in avc.stdout
        assert "SELinux returns hook=1/-13 transition=1/0 nnp_nosuid=1/0 avc=2/-13" in avc.stdout

        incomplete = paired.replace(
            "# entries-in-buffer/entries-written: 12/12",
            "# entries-in-buffer/entries-written: 11/11").replace(
            "init-103 [000] d.... 36.104: avc_args: ssid=0x00000002 tsid=0x00000003 tclass=0x0004 requested=0x00000008\n", "")
        missing = replay(binary, directory, "unpaired-avc", incomplete)
        assert missing.returncode == 0, missing.stderr
        assert "first failed init AVC calls=1 complete=0 overflow=0" in missing.stdout
        assert "first failed init AVC 1 ssid=" not in missing.stdout

        main_denied = replay(binary, directory, "main-denied", MAIN_DENIED)
        assert main_denied.returncode == 0, main_denied.stderr
        assert "first failed init executable open path=/system/bin/servicemanager errno=-13" in main_denied.stdout
        assert "first failed init interpreter open count=0 complete=0" in main_denied.stdout

        service_opened = replay(binary, directory, "service-opened", SERVICE.replace(
            "interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=-13",
            "interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=0xffff800012340000"))
        assert service_opened.returncode == 0, service_opened.stderr
        assert "first failed init interpreter open path=/system/bin/bootstrap/linker64 result=file" in service_opened.stdout
        assert "0xffff800012340000" not in service_opened.stdout

        opened = replay(binary, directory, "opened", GOOD.replace(
            "interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=-2",
            "interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=0xffff800012340000"))
        assert opened.returncode == 0, opened.stderr
        assert "stock-init interpreter open path=/system/bin/bootstrap/linker64 result=file" in opened.stdout
        assert "0xffff800012340000" not in opened.stdout

        no_open = replay(binary, directory, "no-open", GOOD.replace(
            "# entries-in-buffer/entries-written: 6/6", "# entries-in-buffer/entries-written: 4/4"
        ).replace(
            'init-101 [000] d.... 31.101: interpreter_enter: (open_exec+0x0/0x40) filename="/system/bin/bootstrap/linker64"\n', ""
        ).replace(
            'init-101 [000] d..1. 31.102: interpreter_exit: (load_elf_binary+0x40/0x58 <- open_exec) result=-2\n', ""))
        assert no_open.returncode == 0 and "stock-init interpreter open count=0 complete=0" in no_open.stdout

        # The old 64-attempt summary can fill with service launches before a
        # later vendor_init failure. Keep the target diagnostic independent.
        early = "".join(
            f'init-{200 + i} [000] d.... 31.{i:03d}: enter: (do_execveat_common+0x0/0x2c4) filename="/apex/bin/service"\n'
            for i in range(64)
        )
        late = GOOD.replace("# entries-in-buffer/entries-written: 6/6",
                            "# entries-in-buffer/entries-written: 70/70").replace(
                                "init-101 [000] d.... 31.100: enter:",
                                early + "init-101 [000] d.... 31.100: enter:")
        later = replay(binary, directory, "later", late)
        assert later.returncode == 0, later.stderr
        assert "first failed stock-init exec tid=101 path=/system/bin/init ret=-2" in later.stdout
        assert "stock-init interpreter open path=/system/bin/bootstrap/linker64 errno=-2" in later.stdout

        lost = replay(binary, directory, "lost", GOOD.replace("6/6", "5/6"))
        assert lost.returncode != 0 and not lost.stdout
        missing = replay(binary, directory, "missing", GOOD.replace(
            "# entries-in-buffer/entries-written: 6/6\n", ""))
        assert missing.returncode != 0 and not missing.stdout
        overflow = replay(binary, directory, "overflow", GOOD + "x" * 1024 + "\n")
        assert overflow.returncode != 0 and not overflow.stdout
        deleted = replay(binary, directory, "deleted", GOOD.replace(
            'filename="/system/bin/init"', 'filename="/system/bin/init (deleted)"'))
        assert deleted.returncode == 0 and "path=/system/bin/init (deleted)" in deleted.stdout
    print("Composer exec trace replay and loss checks passed")


if __name__ == "__main__":
    main()

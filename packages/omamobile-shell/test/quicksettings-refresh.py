#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the production open-refresh queue and tile reads with real Qt bindings."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--burst-negative", action="store_true")
    args = parser.parse_args()
    source = args.source.read_text()
    start = source.index("  // Open-time reads wait for presentation to settle.")
    end = source.index("  // Host-initiated close", start)
    scheduler = source[start:end]
    if args.burst_negative:
        scheduler = scheduler.replace("openRefreshTimer.start()", "root.runOpenRefresh()")
    if scheduler.count("interval: 3000") != 1:
        raise RuntimeError("Unexpected Connecting timer")
    scheduler = scheduler.replace("interval: 3000", "interval: 30")
    template = Path(__file__).with_name("quicksettings-refresh.qml.in").read_text()
    if template.count("SCHEDULER") != 1:
        raise RuntimeError("Unexpected scheduler template")
    start = source.index("  property var probed: ({})")
    end = source.index("  // Airplane mode:", start)
    probe = source[start:end]
    probe_template = Path(__file__).with_name("quicksettings-probe.qml.in").read_text()
    if probe_template.count("PROBE") != 1:
        raise RuntimeError("Unexpected probe template")
    runner = shutil.which("qmltestrunner6") or shutil.which("/usr/lib/qt6/bin/qmltestrunner") or shutil.which("/usr/lib64/qt6/bin/qmltestrunner") or shutil.which("qmltestrunner")
    if not runner:
        print("quicksettings-refresh: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="qs-refresh-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        test = root / "tst_queue.qml"
        test.write_text(template.replace("SCHEDULER", scheduler))
        (root / "tst_probe.qml").write_text(probe_template.replace("PROBE", probe))
        shutil.copy(args.source.with_name("TilesModel.js"), root)
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QPA_PLATFORMTHEME="generic", XDG_RUNTIME_DIR=str(runtime))
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_GENERIC_PLUGINS", None)
        result = subprocess.run([runner, "-input", str(root)], env=env, capture_output=True, text=True, timeout=12)
        print(result.stdout + result.stderr, end="")
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

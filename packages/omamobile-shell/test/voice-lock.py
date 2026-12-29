#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The power key's lock ends the voice bar's own recording (Voice.qml)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest

TestCase {
    id: root
    name: "VoiceLock"
    property string phase: "idle"
    property bool mine: true
    property int cancelled: 0
    BUSY
    function cancel() { cancelled++; return "ok" }
    LOCK
    function test_lock_data() {
        return [
            { tag: "starting", phase: "starting", mine: true, cancels: 1 },
            { tag: "listening", phase: "listening", mine: true, cancels: 1 },
            { tag: "transcribing", phase: "transcribing", mine: true, cancels: 1 },
            { tag: "not the bar's own", phase: "listening", mine: false, cancels: 0 },
            { tag: "the check before Ask", phase: "result", mine: true, cancels: 0 },
            { tag: "idle", phase: "idle", mine: false, cancels: 0 }
        ];
    }
    function test_lock(data) {
        cancelled = 0;
        phase = data.phase;
        mine = data.mine;
        lock();
        compare(cancelled, data.cancels);
    }
}
"""


def main():
    source = Path(sys.argv[1]).read_text()
    busy = next(l for l in source.splitlines() if l.startswith("  readonly property bool busy:"))
    start = source.index("  function lock() {")
    end = source.index("  }\n", start) + 4
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("voice-lock: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="voice-lock-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_lock.qml").write_text(TEST.replace("BUSY", busy).replace("LOCK", source[start:end]))
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   QT_QPA_PLATFORMTHEME="generic", XDG_RUNTIME_DIR=str(runtime))
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_GENERIC_PLUGINS", None)
        result = subprocess.run([runner, "-input", str(root)], env=env,
                                capture_output=True, text=True, timeout=30)
        print(result.stdout + result.stderr, end="")
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

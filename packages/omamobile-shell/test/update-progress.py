#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The update sheet's progress page ends when the run it follows has died."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest
import "UpdateModel.js" as UpdateModel

TestCase {
    id: root
    name: "UpdateProgress"
    component StdioCollector: QtObject { property bool waitForEnd; property string text }
    component Process: QtObject {
        property bool running: false
        property var command
        property QtObject stdout
        signal exited(int exitCode)
    }
    property var shell: null
    property var manifest: null
    property bool opened: true
    property string page: "progress"
    property var lastResult: null
    property string stepText: ""
    property string progressText: ""
    property var detailLines: []
    property string eventsPath: ""
    property bool updateAvailable: false
    property string authError: ""
    QtObject { id: tailProc; property bool running: false }
    function recheck() {}
    PARTS
    function answer(status) {
        verify(statusProc.running);
        statusOut.text = JSON.stringify(status);
        statusProc.running = false;
        statusProc.exited(0);
    }
    function init() {
        statusProc.running = false;
        opened = true;
        lastResult = null;
        followEvents("/run/events");
        tryCompare(tailProc, "running", true);
        handleEvent("line\\tdownloading");
    }
    function test_runStillGoing() {
        tryCompare(statusProc, "running", true, 1000);
        answer({ running: true, events: "/run/events" });
        compare(page, "progress");
        compare(detailLines, ["downloading"]);
        verify(tailProc.running);
    }
    function test_runDied() {
        tryCompare(statusProc, "running", true, 1000);
        answer({ running: false, unseen: true, last: { result: "interrupted", finished: new Date().toISOString() } });
        compare(page, "result");
        compare(lastResult.result, "interrupted");
        verify(!tailProc.running);
    }
    function test_nothingToShow() {
        tryCompare(statusProc, "running", true, 1000);
        answer({ running: false, unseen: false, last: null });
        compare(page, "overview");
        verify(!tailProc.running);
    }
    function test_openAsksAtOnce() {
        statusProc.running = false;
        opened = false;
        open("{}");
        compare(page, "progress");
        verify(statusProc.running);
    }
}
"""


def block(source, head):
    """The block that starts with the line head, up to its closing brace."""
    start = source.index("\n  " + head) + 1
    return source[start:source.index("\n  }\n", start) + 5]


def main():
    path = Path(sys.argv[1])
    source = path.read_text()
    timer = block(source, "Timer {\n    id: progressCheck")
    if timer.count("interval: 30000") != 1:
        raise RuntimeError("Unexpected timer")
    parts = "\n".join([block(source, "function open("), block(source, "function refreshStatus("),
                       block(source, "function followEvents("), block(source, "function handleEvent("),
                       block(source, "Process {\n    id: statusProc"),
                       timer.replace("interval: 30000", "interval: 40")])
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("update-progress: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="update-progress-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_progress.qml").write_text(TEST.replace("PARTS", parts, 1))
        shutil.copy(path.with_name("UpdateModel.js"), root)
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

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A wrong PIN is marked as seen only when the update sheet's PIN page showed it."""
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
    name: "UpdatePin"
    component StdioCollector: QtObject { property bool waitForEnd }
    component Process: QtObject {
        property bool running: false
        property var command
        property bool stdinEnabled
        property QtObject stdout
        signal started
        signal exited(int exitCode)
        function write(text) {}
        function end(exitCode) { running = false; exited(exitCode); }
    }
    property var ran: []
    QtObject {
        id: quickshell
        function execDetached(argv) { root.ran = root.ran.concat([argv]); }
    }
    property bool opened: true
    property string page: "auth"
    property bool submitting: false
    property bool digits: true
    property string authError: ""
    Item { id: pinField; property string text: "" }
    function refreshStatus() {}
    function recheck() {}
    PIN
    readonly property int acks: ran.filter(a => a === UpdateModel.ACK_ARGV).length
    function enter(text) {
        pinField.text = text;
        submitPin();
        verify(submitting);
    }
    function init() {
        ran = [];
        opened = true;
        page = "auth";
        submitting = false;
    }
    function test_shown() {
        enter("9999");
        compare(acks, 0);
        startProc.end(3);
        compare(authError, "Wrong PIN. Try again.");
        compare(acks, 1);
    }
    function test_closedWhileChecking() {
        enter("9999");
        opened = false;
        startProc.end(3);
        compare(acks, 0, "the next open has to say it");
    }
    function test_leftWhileChecking() {
        enter("9999");
        page = "overview";
        startProc.end(3);
        compare(acks, 0, "the next open has to say it");
    }
    function test_started() {
        enter("1234");
        startProc.end(0);
        compare(acks, 0, "the update's own result isn't marked");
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
    parts = [block(source, "function submitPin("), block(source, "Process {\n    id: startProc")]
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("update-pin: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="update-pin-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_pin.qml").write_text(TEST.replace(
            "PIN\n    readonly", "\n".join(parts).replace("Quickshell.", "quickshell.") + "\n    readonly", 1))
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

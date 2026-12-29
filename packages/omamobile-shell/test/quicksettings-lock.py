#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A lock closes the Wi-Fi and Bluetooth pages, which scan while they are open
(QuickSettings.qml)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path("plugins/omamobile.quicksettings/QuickSettings.qml")

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest

TestCase {
    id: root
    name: "PagesCloseOnLock"
    component Process: QtObject {
        property bool running: false
        property var command
        property SplitParser stdout
    }
    component SplitParser: QtObject { signal read(string line) }
    component Page: QtObject {
        property bool opened: false
        function open() { opened = true }
        function close() { opened = false }
    }
    Page { id: wifiPicker }
    Page { id: bluetoothPanelItem }
    Page { id: recordPanelItem }
    OPENPAGE
    CHECK
    function answer(locked) {
        verify(pageLockCheck.running);
        pageLockCheck.stdout.read(locked);
        pageLockCheck.running = false;
    }
    function test_pages_data() {
        return [{ tag: "wifi", page: wifiPicker }, { tag: "bluetooth", page: bluetoothPanelItem }];
    }
    function test_pages(data) {
        verify(!pageLockTimer.running, "nothing is asked with no page open");
        openPage(data.tag);
        verify(pageLockTimer.running);
        compare(pageLockCheck.command, ["omarchy-shell", "lock", "isLocked"]);
        pageLockTimer.triggered();
        answer("false");
        verify(data.page.opened);
        pageLockTimer.triggered();
        answer("true");
        verify(!data.page.opened);
        verify(!pageLockTimer.running);
    }
    function test_recordPageIsLeftAlone() {
        openPage("record");
        verify(!pageLockTimer.running);
        recordPanelItem.close();
    }
}
"""


def runner():
    return next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)


def run(name, qml):
    program = runner()
    if not program:
        print(name + ": no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix=name + "-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_part.qml").write_text(qml)
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   QT_QPA_PLATFORMTHEME="generic", XDG_RUNTIME_DIR=str(runtime))
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_GENERIC_PLUGINS", None)
        result = subprocess.run([program, "-input", str(root)], env=env,
                                capture_output=True, text=True, timeout=30)
        print(result.stdout + result.stderr, end="")
        return result.returncode


def main():
    source = SOURCE.read_text()
    start = source.index("  function openPage(page) {")
    page = source[start:source.index("\n  }\n", start) + 5]
    start = source.index("  Process {\n    id: pageLockCheck")
    check = source[start:source.index("  // A page's back glyph", start)]
    return run("quicksettings-lock", TEST.replace("OPENPAGE", page).replace("CHECK", check))


if __name__ == "__main__":
    sys.exit(main())

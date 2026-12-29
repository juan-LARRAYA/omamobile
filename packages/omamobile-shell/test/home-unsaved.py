#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""What is typed into a widget's settings survives Home, a turn and a layout
replaced meanwhile (Home.qml, HomeSheets.qml)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HOME = Path("plugins/omamobile.home/Home.qml")
SHEETS = Path("plugins/omamobile.home/HomeSheets.qml")

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest

Item {
    id: root
    width: 300; height: 300
    property bool editing: false
    property bool landscape: false
    property string sheet: ""
    property string settingsId: ""
    property var layout: ({ home: 1 })
    property int page: 0
    function goToPage(n, animate) { page = n }
    QtObject {
        id: homeSheets
        property bool settingsUnsaved: false
        property int asked: 0
        function askDiscard() { asked++ }
    }
    LANDSCAPE
    FUNCTIONS

    QtObject {
        id: settingsFlick
        property var config: ({ text: "old" })
        property var patch: ({})
        property bool confirmRemove: false
        property var item: ({ id: "n1" })
        PUT
        VALUE
        ITEM
    }
    TextEdit {
        id: noteEdit
        anchors.fill: parent
        TEXT
        CHANGED
    }

    // As in the sheet: made by a Loader with its widget already there.
    property var settingsItem: ({ id: "n1" })
    Loader {
        id: form
        active: false
        sourceComponent: Item {
            readonly property var item: root.settingsItem
            property bool confirmRemove: false
            property var patch: ({})
            PUT
            ITEM
        }
    }

    TestCase {
        name: "HomeUnsaved"
        when: windowShown
        function init() {
            root.landscape = false;
            root.editing = false;
            root.sheet = "settings";
            root.settingsId = "n1";
            root.page = 0;
            homeSheets.asked = 0;
        }
        function test_homeKeepsUnsavedEdits() {
            homeSheets.settingsUnsaved = true;
            root.editing = true;
            compare(root.goHome(), "1");
            compare(root.sheet, "settings");
            compare(root.settingsId, "n1");
            compare(root.editing, false);
            compare(root.page, 1);
            compare(homeSheets.asked, 1);
        }
        function test_homeClosesASheetWithoutEdits() {
            homeSheets.settingsUnsaved = false;
            root.goHome();
            compare(root.sheet, "");
            compare(homeSheets.asked, 0);
        }
        function test_turnKeepsUnsavedEdits() {
            homeSheets.settingsUnsaved = true;
            root.editing = true;
            root.landscape = true;
            compare(root.editing, false);
            compare(root.sheet, "settings");
        }
        function test_turnEndsEditMode() {
            homeSheets.settingsUnsaved = false;
            root.editing = true;
            root.landscape = true;
            compare(root.editing, false);
            compare(root.sheet, "");
        }
        function test_hostCloseKeepsUnsavedEdits() {
            homeSheets.settingsUnsaved = true;
            root.close();
            compare(root.sheet, "settings");
            homeSheets.settingsUnsaved = false;
            root.close();
            compare(root.sheet, "");
        }
        function test_firstNewLayoutKeepsTheEdits() {
            form.active = true;
            compare(form.item.patchFor, "n1");
            form.item.put("text", "typed");
            root.settingsItem = { id: "n1", moved: true };
            compare(form.item.patch.text, "typed");
        }
        function test_editsBelongToOneWidget() {
            settingsFlick.item = { id: "n1" };
            settingsFlick.put("text", "typed");
            settingsFlick.item = { id: "n1", moved: true };
            compare(settingsFlick.patch.text, "typed");
            settingsFlick.item = { id: "n2" };
            compare(settingsFlick.patch.text, undefined);
        }
        function test_typingSurvivesANewLayout() {
            settingsFlick.patch = {};
            settingsFlick.config = { text: "old" };
            compare(noteEdit.text, "old");
            noteEdit.forceActiveFocus();
            tryCompare(noteEdit, "activeFocus", true);
            noteEdit.cursorPosition = 3;
            keyClick(Qt.Key_X);
            keyClick(Qt.Key_Y);
            compare(noteEdit.text, "oldxy");
            compare(noteEdit.cursorPosition, 5);
            settingsFlick.config = { text: "old", other: 1 };
            compare(noteEdit.text, "oldxy");
            compare(settingsFlick.patch.text, "oldxy");
            noteEdit.selectAll();
            keyClick(Qt.Key_Backspace);
            settingsFlick.config = { text: "old", other: 2 };
            compare(noteEdit.text, "", "an emptied note stays empty");
        }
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


def function(source, head):
    start = source.index("  function " + head)
    line = source[start:source.index("\n", start)]
    if line.endswith("}"):
        return line
    return source[start:source.index("\n  }\n", start) + 4]


def line(source, start):
    return next(l for l in source.splitlines() if l.strip().startswith(start))


def main():
    home, sheets = HOME.read_text(), SHEETS.read_text()
    names = ["setEditing(on)", "close()", "goHome()"] + (["leaveEditing()"] if "function leaveEditing()" in home else [])
    note = sheets[sheets.index("id: noteEdit"):]
    qml = TEST.replace("LANDSCAPE", line(home, "onLandscapeChanged:"))
    qml = qml.replace("FUNCTIONS", "\n".join(function(home, n) for n in names))
    qml = qml.replace("PUT", line(sheets, "function put(key, value)")).replace("VALUE", line(sheets, "function value(key)"))
    start = sheets.find("        property string patchFor:")
    qml = qml.replace("ITEM", sheets[start:sheets.index("\n        }\n", start) + 10] if start >= 0 else "property string patchFor")
    qml = qml.replace("TEXT", line(note, "text:")).replace("CHANGED", line(note, "onTextChanged:"))
    return run("home-unsaved", qml)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A built-in widget held back by the crash guard, and the Pages sheet's bin,
with real Qt bindings: Home.qml's owlCard, guardRetry and the built-in's hash,
OwlCell.qml's card rules and tap, and the row's confirm lines, spliced into a
small test run by qmltestrunner offscreen. Exits 77 without qmltestrunner."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

plugin = Path(__file__).resolve().parent.parent / "plugins" / "omamobile.home"

TEST = r"""
import QtQuick
import QtTest
import "home/HomeModel.js" as HomeModel
import "home/owl/catalog.js" as OwlCatalog

Item {
    id: root
    property string text: "one"
    property var guardCrashed: ({})
    property var owlApprovals: ({})
    property int writes: 0
    property string created: ""
    function guardWrite() { writes++ }
    function openCreate(mode, id) { created = id }
    function openOwlApproval(id) {}
    function owlBuiltinInfo(type) {
        const text = root.text
        const info = { ok: true, text: text, error: "", refusals: [], program: null, caps: { commands: [], network: false, urls: [], files: [], risks: [] } }
        HASH
        return info
    }
    CARD
    RETRY

    Item {
        id: owlCell
        property var home: root
        property string widgetId: "owl:simonschubert.today"
        property var card: root.owlCard(widgetId)
        property bool editing: false
        QtObject { id: owl; property string error: "" }
        STATE
        property string hintText: HINT
        property bool hintShown: SHOWN
        function tap() TAP
    }

    property var pages: ["a", "b"]
    Repeater {
        id: rows
        model: root.pages.length
        delegate: Item {
            readonly property var layout: root.pages
            CONFIRM
        }
    }

    TestCase {
        name: "HomeGuardCard"
        function init() { root.guardCrashed = {}; root.text = "one"; root.created = ""; owl.error = "" }
        function test_heldBackThenTapped() {
            verify(owlCell.card.state !== "error", owlCell.card.message);
            root.guardCrashed = { "owl:simonschubert.today": owlCell.card.record.hash };
            compare(owlCell.card.state, "error");
            verify(owlCell.hintShown);
            compare(owlCell.hintText, "Tap to try again");
            owlCell.tap();
            compare(root.created, "", "no AI sheet for a built-in");
            compare(JSON.stringify(root.guardCrashed), "{}");
            verify(owlCell.card.state !== "error", "it may run again");
        }
        function test_aNewVersionOrAnOldEntryRuns() {
            root.guardCrashed = { "owl:simonschubert.today": owlCell.card.record.hash };
            root.text = "two";
            owlCell.card = Qt.binding(function() { return root.owlCard(owlCell.widgetId) });
            verify(owlCell.card.state !== "error", "the package changed it");
            root.guardCrashed = { "owl:simonschubert.today": "builtin" };
            verify(owlCell.card.state !== "error", "an entry from before 0.2.205");
        }
        function test_aBuiltinsOwnErrorOffersNoEdit() {
            owl.error = "boom";
            compare(owlCell.cardState, "error");
            verify(!owlCell.hintShown);
            owlCell.tap();
            compare(root.created, "");
        }
        function test_theBinsConfirmStaysWithThePage() {
            rows.itemAt(1).confirm = true;
            compare(rows.itemAt(1).confirm, true);
            root.pages = ["b", "a"];
            compare(rows.itemAt(1).confirm, false);
        }
    }
}
"""


def function(text, name, last="\n  }\n"):
    start = text.index("  function " + name)
    return text[start:text.index(last, start) + len(last)]


def after(text, start, end, at=0):
    begin = text.index(start, at) + len(start)
    return text[begin:text.index(end, begin)]


def main():
    runner = (shutil.which("qmltestrunner6") or shutil.which("/usr/lib/qt6/bin/qmltestrunner")
              or shutil.which("/usr/lib64/qt6/bin/qmltestrunner") or shutil.which("qmltestrunner"))
    if not runner:
        print("home-guard-card: no qmltestrunner")
        return 77
    home, cell, sheets = ((plugin / name).read_text() for name in ("Home.qml", "OwlCell.qml", "HomeSheets.qml"))
    hint = cell.index("      id: hint\n")
    row = sheets.index("            property bool confirm: false\n")
    qml = TEST
    for key, value in {
        "HASH": next(line for line in home.split("\n") if line.startswith("    info.hash = ")),
        "CARD": function(home, "owlCard(widgetId)"),
        "RETRY": function(home, "guardRetry(widgetId)"),
        "STATE": "\n".join(line for line in cell.split("\n") if line.startswith(
            ("  readonly property string cardState:", "  readonly property bool builtin:", "  readonly property bool retries:"))),
        "HINT": after(cell, "      text: ", "\n", hint),
        "SHOWN": after(cell, "      visible: ", "\n", hint),
        "TAP": "{" + after(cell, "    onClicked: {", "\n    }\n") + "\n}",
        "CONFIRM": sheets[row:sheets.index("\n\n", row)],
    }.items():
        qml = qml.replace(key, value, 1)
    with tempfile.TemporaryDirectory(prefix="home-guard-card-") as directory:
        root = Path(directory)
        shutil.copytree(plugin, root / "home")
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        test = root / "tst_guard_card.qml"
        test.write_text(qml)
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QPA_PLATFORMTHEME="generic",
                   XDG_RUNTIME_DIR=str(runtime), QML_DISABLE_DISK_CACHE="1")
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_GENERIC_PLUGINS", None)
        result = subprocess.run([runner, "-input", str(test)], env=env, capture_output=True, text=True, timeout=30)
        print(result.stdout + result.stderr, end="")
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())

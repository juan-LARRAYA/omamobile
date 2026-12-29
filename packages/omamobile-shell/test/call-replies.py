#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Call.qml closes the "Decline and send" list with the call it was for."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest
import "CallModel.js" as CallModel

TestCase {
    id: root
    name: "CallReplies"
    CALLSTATE
    QtObject { id: callCard; property bool showReplies: false }
    function show(calls) {
        callState = CallModel.parseLine(JSON.stringify({ agent: true, calls: calls, replies: ["Later"] }));
    }
    function call(id, state, started) {
        return { id: id, number: "+12025550123", name: "", direction: "incoming", state: state, startedMs: started };
    }
    function init() {
        locked = true;
        show([call("/c/1", "ringing-in", 1000)]);
        compare(mode, "incoming");
        callCard.showReplies = true;
    }
    function test_staysForTheSameCall() {
        show([call("/c/1", "ringing-in", 1000)]);
        verify(callCard.showReplies);
    }
    function test_closesWhenTheCallerHangsUp() {
        show([]);
        verify(!callCard.showReplies);
        show([call("/c/2", "ringing-in", 2000)]);
        verify(!callCard.showReplies);
    }
    function test_closesForAnotherCaller() {
        show([call("/c/1", "ringing-in", 1000), call("/c/2", "ringing-in", 2000)]);
        compare(ringingCall.id, "/c/2");
        verify(!callCard.showReplies);
    }
    function test_closesWhenAnswered() {
        show([call("/c/1", "active", 1000)]);
        compare(mode, "in-call");
        verify(!callCard.showReplies);
    }
}
"""


def main():
    path = Path(sys.argv[1])
    source = path.read_text()
    start = source.index("  property var callState:")
    end = source.index("  onCurrentCallChanged:", start)
    # The test stands in for the card: the real one has to have both names.
    if "    CallCard {\n      id: callCard\n" not in source:
        raise RuntimeError("Call.qml has no callCard")
    if "  property bool showReplies: false\n" not in path.with_name("CallCard.qml").read_text():
        raise RuntimeError("CallCard.qml has no showReplies")
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("call-replies: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="call-replies-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_replies.qml").write_text(TEST.replace("CALLSTATE", source[start:end]))
        shutil.copy(path.with_name("CallModel.js"), root)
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

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A new speech model waits for the recording under way (Voice.qml)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest
import "VoiceModel.js" as VoiceModel

TestCase {
    id: root
    name: "VoiceModelSwitch"
    component Process: QtObject {
        property bool running: false
        property var command
        property QtObject stdout
        signal exited(int exitCode)
    }
    component SplitParser: QtObject { signal read(string line) }
    property string phase: "idle"
    BUSY
    property string modelId: "base.en"
    property var installed: ["base.en", "small.en", "tiny.en"]
    property string downloading: ""
    property string downloadText: ""
    property string modelError: ""
    function refreshModels() {}
    PARTS
    function init() {
        phase = "idle";
        modelId = "base.en";
        switchProc.running = false;
        switchProc.command = undefined;
    }
    function test_idle() {
        chooseModel("small.en");
        verify(switchProc.running);
        compare(switchProc.command, VoiceModel.switchArgv("small.en"));
    }
    function test_waitsForTheRecording() {
        phase = "listening";
        chooseModel("small.en");
        compare(modelId, "base.en", "the model in use until then");
        verify(!switchProc.running);
        phase = "transcribing";
        verify(!switchProc.running);
        phase = "delivered";
        verify(switchProc.running);
        compare(modelId, "small.en");
        compare(switchProc.command, VoiceModel.switchArgv("small.en"));
        switchProc.running = false;
        phase = "listening";
        phase = "idle";
        verify(!switchProc.running, "once");
    }
    function test_downloadEndsWhileListening() {
        phase = "listening";
        downloading = "small.en";
        downloadProc.exited(0);
        verify(!switchProc.running);
        phase = "idle";
        verify(switchProc.running);
    }
    function test_backToTheModelInUse() {
        phase = "listening";
        chooseModel("small.en");
        chooseModel("base.en");
        phase = "idle";
        verify(!switchProc.running);
    }
    function test_lastChoiceCounts() {
        phase = "listening";
        chooseModel("small.en");
        chooseModel("tiny.en");
        verify(!switchProc.running);
        phase = "idle";
        compare(switchProc.command, VoiceModel.switchArgv("tiny.en"));
    }
}
"""


def main():
    path = Path(sys.argv[1])
    source = path.read_text()
    busy = next(l for l in source.splitlines() if l.startswith("  readonly property bool busy:"))
    start = source.index("  function chooseModel(id) {")
    end = source.index("  // ---", start)
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("voice-model-switch: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="voice-model-switch-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_switch.qml").write_text(TEST.replace("BUSY", busy).replace("PARTS", source[start:end]))
        shutil.copy(path.with_name("VoiceModel.js"), root)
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

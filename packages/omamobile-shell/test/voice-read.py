#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the voice bar's own state and transcript code with real Qt bindings."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def block(source, head):
    """The block that starts with the line head, up to its closing brace."""
    start = source.index("\n  " + head) + 1
    return source[start:source.index("\n  }\n", start) + 5]


def main():
    path = Path(sys.argv[1])
    source = path.read_text()
    parts = [block(source, "function %s(" % name) for name in
             ("cancel", "reset", "handleVox", "stopRead", "applyTranscript")]
    timer = block(source, "Timer {\n    id: readTimer")
    timer, count = re.subn(r"interval: 200\b", "interval: 20", timer)
    if count != 1:
        raise RuntimeError("Unexpected read timer")
    parts += [timer, block(source, "Process {\n    id: readProc")]
    template = Path(__file__).with_name("voice-read.qml.in").read_text()
    if template.count("VOICE") != 1:
        raise RuntimeError("Unexpected template")
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("voice-read: no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="voice-read-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        (root / "tst_read.qml").write_text(template.replace(
            "VOICE", "\n".join(parts).replace("Quickshell.", "quickshell.")))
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

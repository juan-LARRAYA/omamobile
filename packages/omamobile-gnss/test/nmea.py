#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""omamobile-gnss-nmea for real, on a FIFO and a socket in a scratch directory:
it exits when the last client has gone even if the engine sends nothing, and
keeps a client that is silent, that sent something or that only shut down its
writing side."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

bridge = Path(__file__).resolve().parent.parent / "lib" / "omamobile-gnss-nmea"
SENTENCE = b"$GPGSV,1,1,00*79\r\n"


def client(run):
    path = run / "nmea.sock"
    for _ in range(100):
        try:
            c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            c.settimeout(8)
            c.connect(str(path))
            return c
        except OSError:
            c.close()
            time.sleep(0.1)
    raise SystemExit("not ok - the bridge doesn't listen")


def main():
    with tempfile.TemporaryDirectory(prefix="gnss-nmea-") as directory:
        run = Path(directory)
        fifo = run / "fifo"
        os.mkfifo(fifo)
        process = subprocess.Popen([sys.executable, bridge, "--fifo", fifo, "--run", run, "--idle-exit", "1"],
                                   stderr=subprocess.DEVNULL)
        try:
            first, second = client(run), client(run)
            first.send(b"hello")
            second.shutdown(socket.SHUT_WR)
            time.sleep(7)  # past a wake-up of the loop (5 s) and the idle exit
            assert process.poll() is None, "exits with two silent clients"
            with open(fifo, "wb", buffering=0) as engine:
                engine.write(SENTENCE)
            assert first.recv(100) == SENTENCE, "a client that sent something gets no sentence"
            assert second.recv(100) == SENTENCE, "a client that stopped writing gets no sentence"
            first.close()
            second.close()
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                raise AssertionError("still runs 30 s after the last client left a silent engine") from None
            assert process.returncode == 0, "exits with an error"
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


if __name__ == "__main__":
    try:
        main()
    except AssertionError as problem:
        print(f"not ok - {problem}")
        sys.exit(1)

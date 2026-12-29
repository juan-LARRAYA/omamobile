#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Send one preverified RAM payload to the stock D1 Composer fixture on macOS."""

import argparse
from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
import runpy
import select
import subprocess
import sys
import time


def exchange(fd, source, size, digest, deadline):
    def await_io(read=False):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Composer USB transfer deadline expired")
        ready = select.select([fd] if read else [], [] if read else [fd], [], remaining)
        if not (ready[0] if read else ready[1]):
            raise TimeoutError("Composer USB transfer deadline expired")

    def send(data):
        pending = memoryview(data)
        while pending:
            await_io()
            try:
                written = os.write(fd, pending)
            except BlockingIOError:
                continue
            if not written:
                raise OSError("Composer USB endpoint stopped accepting bytes")
            pending = pending[written:]

    def check_reply(expected):
        offset = 0
        while offset < len(expected):
            await_io(read=True)
            try:
                chunk = os.read(fd, len(expected) - offset)
            except BlockingIOError:
                continue
            if not chunk or not expected[offset:].startswith(chunk):
                raise OSError("Unexpected Composer fixture response")
            offset += len(chunk)

    send(b"GRIZZLY-COMPOSER-1\n")
    check_reply(f"GRIZZLY-COMPOSER-READY {size} {digest}\n".encode())
    while chunk := source.read(65536):
        send(chunk)
    check_reply(b"GRIZZLY-COMPOSER-OK\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    parser.add_argument("--port", help="specify the verified fixture callout")
    parser.add_argument("--wait", type=int, default=35,
                        help="verified USB callout discovery window in seconds (default 35; max 60)")
    parser.add_argument("--observe", type=Path,
                        help="save USB fixture enumeration changes to a new private JSONL file")
    args = parser.parse_args()
    if not 1 <= args.wait <= 60:
        parser.error("--wait must be between 1 and 60 seconds")
    scripts = Path(__file__).resolve().parent
    usb = runpy.run_path(str(scripts / "check-stock-usb2.py"))
    transport = runpy.run_path(str(scripts / "stock-nv-transport.py"))
    try:
        with args.payload.open("rb") as source:
            size = os.fstat(source.fileno()).st_size
            if not 0 < size <= 150_000_000:
                raise ValueError("unexpected Composer payload size")
            digest = hashlib.file_digest(source, "sha256").hexdigest()
            source.seek(0)
            observation = usb["open_observation"](args.observe) if args.observe else nullcontext()
            with observation as stream:
                port = usb["wait_for_port"](args.port, args.wait, stream)
            with transport["open_serial"](port, usb["configure_tty"]) as fd:
                exchange(fd, source, size, digest, time.monotonic() + 42)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Composer transfer failed: {error}\n")
    print(f"Composer fixture verified {size} payload bytes")
if __name__ == "__main__":
    sys.exit(main())

# SPDX-License-Identifier: MIT
"""Hyprland's request socket, as far as lock_watch asks it: answers j/locked with
the contents of a file.   compositor.py RUNTIME_DIR NAME ANSWER_FILE"""
import os
import socket
import sys

runtime, name, answer = sys.argv[1:]
d = os.path.join(runtime, '1000', 'hypr', name)
os.makedirs(d)
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.bind(os.path.join(d, '.socket.sock'))
s.listen(8)
while True:
    c, _ = s.accept()
    with c:
        if c.recv(64) == b'j/locked':
            with open(answer) as f:
                c.sendall(f.read().encode())

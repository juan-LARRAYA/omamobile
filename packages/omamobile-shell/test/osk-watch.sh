#!/bin/bash
# SPDX-License-Identifier: MIT
# Tests for the native C omamobile-osk-watch (src/osk-watch.c) on a private
# session bus against a fake sm.puri.OSK0 service.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if [[ -z ${DBUS_TEST_INNER:-} ]]; then
  if ! command -v dbus-run-session >/dev/null; then
    echo "ok - osk-watch # SKIP no dbus-run-session"
    exit 0
  fi
  DBUS_TEST_INNER=1 exec dbus-run-session -- bash "${BASH_SOURCE[0]}" "$@"
fi
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
if [[ -n ${OMAMOBILE_SHELL_BUILDDIR:-} && -x $OMAMOBILE_SHELL_BUILDDIR/omamobile-osk-watch ]]; then
  bin=$OMAMOBILE_SHELL_BUILDDIR/omamobile-osk-watch
else
  make -s -C "$here/src" BUILDDIR="$t" "$t/omamobile-osk-watch"
  bin=$t/omamobile-osk-watch
fi
cat >"$t/fake-osk.py" <<'PY'
import sys, dbus, dbus.service, dbus.mainloop.glib
from gi.repository import GLib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
IFACE = "sm.puri.OSK0"
class OSK(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, "/sm/puri/OSK0")
        self.visible = False
    @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="ss", out_signature="v")
    def Get(self, iface, prop):
        return dbus.Boolean(self.visible)
    @dbus.service.signal(dbus.PROPERTIES_IFACE, signature="sa{sv}as")
    def PropertiesChanged(self, iface, changed, invalidated): pass
bus = dbus.SessionBus()
name = dbus.service.BusName(IFACE, bus)
osk = OSK(bus)
loop = GLib.MainLoop()
def on_stdin(src, cond):
    line = sys.stdin.readline()
    if not line or line.strip() == "quit":
        loop.quit(); return False
    cmd = line.strip()
    if cmd == "show":
        osk.visible = True; osk.PropertiesChanged(IFACE, {"Visible": dbus.Boolean(True)}, [])
    elif cmd == "hide":
        osk.visible = False; osk.PropertiesChanged(IFACE, {"Visible": dbus.Boolean(False)}, [])
    return True
GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, on_stdin)
print("ready", flush=True)
loop.run()
PY
mkfifo "$t/fifo"
"$bin" >"$t/out" & w=$!
sleep 0.4
python3 "$t/fake-osk.py" <"$t/fifo" >"$t/ready" & f=$!
exec 4>"$t/fifo"
for _ in $(seq 30); do grep -q ready "$t/ready" 2>/dev/null && break; sleep 0.1; done
sleep 0.2; echo show >&4; sleep 0.3; echo show >&4; sleep 0.2; echo hide >&4; sleep 0.3
echo show >&4; sleep 0.3; echo quit >&4; exec 4>&-; wait "$f"; sleep 0.4
kill "$w" 2>/dev/null || true; wait "$w" 2>/dev/null || true
got=$(tr '\n' '|' <"$t/out")
want="visible false|visible true|visible false|visible true|visible false|"
[[ $got == "$want" ]] || { echo "not ok - osk-watch: got '$got', want '$want'" >&2; exit 1; }
echo "ok - osk-watch: tracks sm.puri.OSK0 visibility and service exit"

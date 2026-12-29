#!/bin/sh
# SPDX-License-Identifier: MIT
# tile-state.sh: one read-only pass over the backends of the quick-settings
# tiles that have no Quickshell service, printed as key=value lines for
# TilesModel.parseProbe. "none" means the tile has no backend on this device.
# Nothing here writes; each probe is bounded by timeout so a hung daemon
# cannot hold the sheet's refresh.
#
#   airplane      on when every Wi-Fi, Bluetooth and WWAN rfkill switch is
#                 soft-blocked (none without such a switch)
#   hotspot       on while NetworkManager's "Hotspot" connection is up
#   powerprofile  power-profiles-daemon's active profile
#   theme_mode    light or dark, as Omarchy resolves the current theme
#   theme_name    the current theme's directory name
#   nightlight    on while hyprsunset runs warmer than identity
#   stayawake     on while Omarchy's stay-awake indicator exists
#   record        on while omamobile-screenrecord (wf-recorder) records
#   data          on while omamobile-sit-data.service is active or being
#                 started again; none without omamobile-sitd running
#   data_status   the operator's name (never a bare network code) and the
#                 technology when registered, else "No signal"; with data
#                 on, "No APN" or "Connecting" while no connection is up,
#                 and "Roaming, paused" when roaming with data roaming off;
#                 with no modem, the one line omamobile-modem-start left in
#                 /run/omamobile/modem-refused when it refused to start
#                 the modem this boot (a stale marker from a hang, a phone
#                 not yet provisioned), so the tile can say why
#   data_signal   the signal, 0-100, while registered; -1 otherwise
#   data_switch   off when the modem's switch (omamobile-modem-switch, the
#                 Mobile network page) has the modem off for this boot: the
#                 tile stays dimmed but keeps its chevron, so the page that
#                 turns it back on can be reached; absent otherwise
#   dictation     voxtype: on while recording, busy while transcribing, off
#                 when idle; down when its user service isn't running, none
#                 without voxtype (in the root image; Remove > Dictation
#                 takes it out)

t() { timeout 3 "$@" 2>/dev/null; }
have() { command -v "$1" >/dev/null 2>&1; }

# A private scratch directory for the concurrent probes. mktemp -d first, then
# mktemp in the user's runtime directory; as a last resort a mkdir -m 700 with
# no -p, which fails instead of accepting a directory someone else made first.
rtd=${XDG_RUNTIME_DIR:-/tmp}
tmp=$(mktemp -d 2>/dev/null) || tmp=$(mktemp -d -p "$rtd" 2>/dev/null) ||
  { tmp="$rtd/omamobile-tile-state.$$"; mkdir -m 700 "$tmp" 2>/dev/null; } || {
    echo "tile-state.sh: no private scratch directory" >&2; exit 1; }
trap 'rm -rf "$tmp"' EXIT

# airplane: read /sys/class/rfkill directly (zero fork) when present, falling
# back to rfkill(8). OMAMOBILE_RFKILL_SYSFS overrides the sysfs path for tests.
rfkill_dir=${OMAMOBILE_RFKILL_SYSFS:-/sys/class/rfkill}
n_rf=0 b_rf=0
for rf in "$rfkill_dir"/rfkill*; do
  [ -r "$rf/type" ] && [ -r "$rf/soft" ] || continue
  read -r rtype < "$rf/type"
  case $rtype in
    wlan|bluetooth|wwan)
      n_rf=$((n_rf + 1))
      read -r rsoft < "$rf/soft"
      [ "$rsoft" = 1 ] && b_rf=$((b_rf + 1))
      ;;
  esac
done
if [ "$n_rf" -gt 0 ]; then
  if [ "$b_rf" -eq "$n_rf" ]; then echo "airplane=on"; else echo "airplane=off"; fi
elif have rfkill; then
  t rfkill -rn -o TYPE,SOFT | awk '
    $1 == "wlan" || $1 == "bluetooth" || $1 == "wwan" { n++; if ($2 == "blocked") b++ }
    END { print "airplane=" (n == 0 ? "none" : (b == n ? "on" : "off")) }'
else
  echo "airplane=none"
fi

# stayawake
if [ -e "$HOME/.local/state/omarchy/indicators/stay-awake" ]; then
  echo "stayawake=on"
else
  echo "stayawake=off"
fi

# theme_name
name_file="$HOME/.local/state/omarchy/current/theme.name"
[ -r "$name_file" ] && { read -r tname < "$name_file"; echo "theme_name=$tname"; }

# Run IPC and CLI probes concurrently so the sheet doesn't wait for their
# serial sum (especially Python powerprofilesctl, which is replaced by a direct
# busctl D-Bus property read when busctl is available).
(
  if have nmcli; then
    if t nmcli -t -f NAME connection show --active | grep -cx Hotspot >/dev/null; then
      echo "hotspot=on"
    else
      echo "hotspot=off"
    fi
  else
    echo "hotspot=none"
  fi
) > "$tmp/hotspot" &

(
  profile=""
  if have busctl; then
    raw=$(t busctl --system get-property org.freedesktop.UPower.PowerProfiles \
      /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile)
    case $raw in
      's "'*'"') q='"'; profile=${raw#s $q}; profile=${profile%$q} ;;
    esac
  fi
  [ -n "$profile" ] || profile=$(have powerprofilesctl && t powerprofilesctl get)
  echo "powerprofile=${profile:-none}"
) > "$tmp/powerprofile" &

(
  if have omarchy-theme-color; then
    echo "theme_mode=$(t omarchy-theme-color mode)"
  fi
) > "$tmp/theme_mode" &

(
  if have hyprsunset && have omarchy-toggle-nightlight; then
    case $(t omarchy-toggle-nightlight --status) in
      *'"enabled":true'*) echo "nightlight=on" ;;
      *) echo "nightlight=off" ;;
    esac
  else
    echo "nightlight=none"
  fi
) > "$tmp/nightlight" &

(
  if have omamobile-screenrecord && have wf-recorder; then
    echo "record=$(t omamobile-screenrecord status || echo off)"
  else
    echo "record=none"
  fi
) > "$tmp/record" &

# dictation: the daemon writes idle, recording or transcribing to its state
# file (state_file = "auto" in Omarchy's voxtype config). A stale file
# outlives a stopped daemon, so the user service has to be active too.
(
  if have voxtype; then
    if t systemctl --user is-active --quiet voxtype.service; then
      vstate=
      [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -r "$XDG_RUNTIME_DIR/voxtype/state" ] && read -r vstate < "$XDG_RUNTIME_DIR/voxtype/state"
      case $vstate in
        recording) echo "dictation=on" ;;
        transcribing) echo "dictation=busy" ;;
        *) echo "dictation=off" ;;
      esac
    else
      echo "dictation=down"
    fi
  else
    echo "dictation=none"
  fi
) > "$tmp/dictation" &

wait
cat "$tmp/hotspot" "$tmp/powerprofile" "$tmp/theme_mode" "$tmp/nightlight" "$tmp/record" "$tmp/dictation" 2>/dev/null

# data: the daemon's public state is world-readable; the bearer service's
# state is what "data on|off" switches.
# The status names the operator only by name: sitd's "operator" falls back
# to the numeric network code, which reads as noise, so a bare code is left
# out and the technology stands alone.
state=${OMAMOBILE_SIT_STATE:-/run/omamobile-sit/state.json}
sit_config=${OMAMOBILE_SIT_CONFIG:-/etc/omamobile/modem-sit.conf}
if have omamobile-sit && [ -r "$state" ] && have python3; then
  # With no bearer the service ends and systemd starts it again 10 s later
  # ("activating"): mobile data is still switched on then.
  unit=$(t systemctl is-active omamobile-sit-data.service)
  case $unit in
    active | activating) data=on ;;
    *) data=off ;;
  esac
  echo "data=$data"
  python3 -I -c '
import json, sys
try:
    m = json.load(open(sys.argv[1])).get("modem") or {}
except (OSError, ValueError):
    sys.exit(0)
if not isinstance(m, dict):
    sys.exit(0)
if m.get("state") != "registered":
    print("data_signal=-1")
    print("data_status=No signal")
    sys.exit(0)
try:
    signal = max(0, min(100, int(m.get("signal") or 0)))
except (TypeError, ValueError):
    signal = 0
print("data_signal=%d" % signal)
def roaming_allowed(path):
    # As omamobile-sit-data reads it: on unless the file says no.
    import configparser
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path)
        return parser.getboolean("data", "roaming", fallback=True)
    except (OSError, ValueError, configparser.Error):
        return True
# Switched on is not connected: sitd says whether it holds an internet
# bearer, and a service being started again has no link, whatever sitd says.
unit = sys.argv[2]
if unit in ("active", "activating"):
    if m.get("data_available", True) is False:
        print("data_status=No APN")
        sys.exit(0)
    # The bearer can be up here: the service only leaves out its route.
    if m.get("registration") == "roaming" and not roaming_allowed(sys.argv[3]):
        print("data_status=Roaming, paused")
        sys.exit(0)
    if unit == "activating" or m.get("data", True) is False:
        print("data_status=Connecting")
        sys.exit(0)
name = str(m.get("operator_name", m.get("operator")) or "").strip()
if name.replace(" ", "").isdigit():
    name = ""
words = [w for w in (name, str(m.get("tech") or "").strip()) if w]
print("data_status=" + " ".join(words))
' "$state" "$unit" "$sit_config"
else
  echo "data=none"
  refused=${OMAMOBILE_MODEM_REFUSED:-/run/omamobile/modem-refused}
  why=
  if [ -r "$refused" ]; then
    why=$(head -n1 "$refused" 2>/dev/null | head -c 48)
  fi
  # A modem the owner switched off is not "no modem": its page has the
  # switch that turns it back on, so the tile keeps its chevron.
  switch=${OMAMOBILE_MODEM_SWITCH:-/usr/lib/omamobile-vendor/omamobile-modem-switch}
  if [ -x "$switch" ] && have python3 &&
     "$switch" status 2>/dev/null | python3 -I -c '
import json, sys
try:
    s = json.load(sys.stdin)
except ValueError:
    sys.exit(1)
sys.exit(0 if isinstance(s, dict) and s.get("available") and not s.get("running") else 1)
'; then
    echo "data_switch=off"
    [ -n "$why" ] || why="Modem off"
  fi
  if [ -n "$why" ]; then echo "data_status=$why"; fi
fi

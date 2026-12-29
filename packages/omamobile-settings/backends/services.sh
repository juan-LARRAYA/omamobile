#!/bin/bash
# SPDX-License-Identifier: MIT
# The services behind Wi-Fi, Bluetooth, sound and cellular, for the Settings app's Services page. Prints one line of JSON.
#   services.sh get        {"services":[{"id":"network","state":"ok","restarts":0,"fix":""},...]}
#   services.sh start ID   starts that service again, waits until it settles, then answers like get; "error" when it
#                          did not come up. Only a service that is down is started: a running one is left alone.
# state: ok | busy (starting or stopping) | off (switched off, or not meant to run now) | failed (it crashed, keeps
# crashing, or is enabled and not running). A service that is not installed is left out.
# fix, only when failed: "start" (this script can start it) or "reboot" (the modem's software starts once per boot, and
# starting mobile data without the phone service would start that one again too).
# System units are started through polkit (50-omamobile-settings-services.rules: these units, start and reset-failed
# only); sound runs in the user's own systemd. Every command runs under `timeout`.
set -euo pipefail
set +x
export LC_ALL=C
fail() { printf '{"error":"%s"}\n' "$1"; exit 2; }
# id, manager, unit, fix, "switched" when being off is normal although the unit is there
table='network system NetworkManager.service start always
wifilogin system wpa_supplicant.service start always
bluetooth system bluetooth.service start always
sound user pipewire.service start always
soundroutes user wireplumber.service start always
modem system omamobile-modem.service reboot switched
phone system omamobile-sitd.service reboot switched
data system omamobile-sit-data.service start switched'
usage="usage: get | start ID"
verb=${1:-}; want=${2:-}
case $verb in
  get) [[ $# -eq 1 ]] || fail "$usage" ;;
  start) [[ $# -eq 2 ]] || fail "$usage" ;;
  *) fail "$usage" ;;
esac
ctl() { # MANAGER SECONDS ARGS...
  local m=$1 t=$2; shift 2
  if [[ $m == user ]]; then timeout "$t" systemctl --user "$@"; else timeout "$t" systemctl --no-ask-password "$@"; fi
}
# sets $state and $restarts from one `systemctl show`; state is "missing" when the unit is not installed and "unknown"
# when systemd does not answer
look() { # MANAGER UNIT KIND
  local out k v load='' active='' sub='' enabled='' cond=''
  state=unknown restarts=0
  out=$(ctl "$1" 3 show -p LoadState,ActiveState,SubState,NRestarts,UnitFileState,ConditionResult -- "$2" 2>/dev/null) || return 0
  while IFS='=' read -r k v; do
    case $k in
      LoadState) load=$v ;; ActiveState) active=$v ;; SubState) sub=$v ;; UnitFileState) enabled=$v ;;
      ConditionResult) cond=$v ;; NRestarts) [[ $v =~ ^[0-9]{1,9}$ ]] && restarts=$v ;;
    esac
  done <<< "$out"
  case $load in
    '') return 0 ;; masked) state=off; return 0 ;; loaded) ;; *) state=missing; return 0 ;;
  esac
  case $active in
    active) state=ok ;;
    failed) state=failed ;;
    activating | deactivating | reloading)
      # One retry can be a hiccup; more than one is a crash loop. Not so for mobile data, which gives up and is started
      # again for as long as the network gives no connection.
      if [[ $sub == auto-restart && $restarts -gt 1 && $3 == always ]]; then state=failed; else state=busy; fi ;;
    inactive) if [[ $3 == always && $enabled == enabled && $cond == yes ]]; then state=failed; else state=off; fi ;;
  esac
}
# omamobile-sit-data requires omamobile-sitd, which may require omamobile-modem: only start it on top of a running sitd
phone_up() { local state restarts; look system omamobile-sitd.service switched; [[ $state == ok ]]; }
report() { # prints the list; $1 is an error text or empty
  local id manager unit fix kind list='' answered=''
  while read -r id manager unit fix kind; do
    look "$manager" "$unit" "$kind"
    [[ $state == unknown ]] && continue
    answered=1
    [[ $state == missing ]] && continue
    [[ $state == failed ]] || fix=''
    [[ $id != data || -z $fix ]] || phone_up || fix=reboot
    list+="${list:+,}{\"id\":\"$id\",\"state\":\"$state\",\"restarts\":$restarts,\"fix\":\"$fix\"}"
  done <<< "$table"
  [[ -n $answered ]] || fail "systemd did not answer"
  if [[ -n $1 ]]; then printf '{"services":[%s],"error":"%s"}\n' "$list" "$1"; else printf '{"services":[%s]}\n' "$list"; fi
}
err=''
if [[ $verb == start ]]; then
  row=$(awk -v id="$want" '$1 == id' <<< "$table")
  [[ -n $row ]] || fail "unknown service"
  read -r _ manager unit fix kind <<< "$row"
  [[ $want != data ]] || phone_up || fix=reboot
  [[ $fix == start ]] || fail "this service only starts with the phone"
  look "$manager" "$unit" "$kind"
  if [[ $state == failed ]]; then
    # a service that crashed too often is refused until its counter is cleared
    ctl "$manager" 3 reset-failed -- "$unit" >/dev/null 2>&1 || true
    ctl "$manager" 12 start -- "$unit" >/dev/null 2>&1 || err="it did not start"
    # a service can start and crash at once: the state a moment later decides
    if [[ -z $err ]]; then sleep 1; look "$manager" "$unit" "$kind"; [[ $state == ok ]] || err="it started and stopped again"; fi
  elif [[ $state != ok ]]; then err="it is not down"
  fi
fi
report "$err"

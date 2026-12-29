#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/services.sh with a stand-in for systemctl: PATH holds only the stub and links to a few base tools, so no real
# service is read or started. Each unit's state is a file; every changing call is logged.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/base" "$tmp/u"
for t in bash awk cat timeout env; do p=$(command -v "$t") && ln -s "$p" "$tmp/base/$t"; done
printf '#!/bin/bash\n' > "$tmp/bin/sleep"
cat > "$tmp/bin/systemctl" <<'EOT'
#!/bin/bash
[ -n "${DEAD:-}" ] && exit 1
m=system; [ "$1" = --user ] && m=user; shift
[ "$m" = user ] || [ "$1" != --no-ask-password ] || shift
verb=$1; unit=${!#}; f=$T/u/$unit
case $verb in
  show) if [ -f "$f" ]; then cat "$f"; else echo LoadState=not-found; echo ActiveState=inactive; fi ;;
  *) echo "$m $verb $unit" >> "$T/calls"
     [ "$verb" = start ] || exit 0
     [ -n "${STARTFAIL:-}" ] && exit 1
     [ -n "${CRASHES:-}" ] || printf 'LoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=0\n' > "$f" ;;
esac
EOT
chmod +x "$tmp/bin/"*
unit() { printf 'LoadState=loaded\nActiveState=%s\nSubState=%s\nNRestarts=%s\nUnitFileState=%s\nConditionResult=%s\n' "$2" "$3" "$4" "$5" "${6:-yes}" > "$tmp/u/$1.service"; }
run() { env -i PATH="$tmp/bin:$tmp/base" T="$tmp" DEAD="${DEAD:-}" STARTFAIL="${STARTFAIL:-}" CRASHES="${CRASHES:-}" bash "$src/backends/services.sh" "$@"; }
check() { [[ $1 == "$2" ]] || { echo "FAIL ($3): got: $1 want: $2" >&2; exit 1; }; }
calls() { [[ -f $tmp/calls ]] && cat "$tmp/calls"; rm -f "$tmp/calls"; }
s() { printf '{"id":"%s","state":"%s","restarts":%s,"fix":"%s"}' "$@"; }

check "$(run get)" '{"services":[]}' "nothing installed"
unit NetworkManager active running 0 enabled
unit bluetooth failed failed 0 enabled
unit omamobile-sitd failed failed 0 disabled
check "$(run get)" "{\"services\":[$(s network ok 0 ''),$(s bluetooth failed 0 start),$(s phone failed 0 reboot)]}" "running, crashed, and the modem's"
check "$(calls)" "" "get changes nothing"
rm "$tmp/u/omamobile-sitd.service"

# being off: a fault only for an enabled unit whose conditions hold, never for one the user switches
unit NetworkManager inactive dead 0 enabled
unit wpa_supplicant inactive dead 0 disabled
unit bluetooth inactive dead 0 enabled no
unit omamobile-sit-data inactive dead 0 enabled
check "$(run get)" "{\"services\":[$(s network failed 0 start),$(s wifilogin off 0 ''),$(s bluetooth off 0 ''),$(s data off 0 '')]}" "off or missing"
printf 'LoadState=masked\nActiveState=inactive\n' > "$tmp/u/NetworkManager.service"
check "$(run get)" "{\"services\":[$(s network off 0 ''),$(s wifilogin off 0 ''),$(s bluetooth off 0 ''),$(s data off 0 '')]}" "masked"
rm "$tmp"/u/*

# one retry is not a crash loop, more are
unit bluetooth activating auto-restart 1 enabled; check "$(run get)" "{\"services\":[$(s bluetooth busy 1 '')]}" "first retry"
unit bluetooth activating auto-restart 4 enabled; check "$(run get)" "{\"services\":[$(s bluetooth failed 4 start)]}" "crash loop"
# mobile data is started again for as long as there is no connection: that is no crash loop
unit omamobile-sitd active running 0 enabled; unit omamobile-sit-data activating auto-restart 4 enabled
check "$(run get)" "{\"services\":[$(s bluetooth failed 4 start),$(s phone ok 0 ''),$(s data busy 4 '')]}" "mobile data waits for a connection"; rm "$tmp"/u/omamobile-*

# start: clears the counter first, and only for a service that is down
check "$(run start bluetooth)" "{\"services\":[$(s bluetooth ok 0 '')]}" "start"
check "$(calls)" "$(printf 'system reset-failed bluetooth.service\nsystem start bluetooth.service')" "start calls"
check "$(run start bluetooth)" "{\"services\":[$(s bluetooth ok 0 '')]}" "already running"
check "$(calls)" "" "a running service is left alone"
rm "$tmp"/u/*
unit wireplumber failed failed 0 enabled
run start soundroutes > /dev/null; check "$(calls)" "$(printf 'user reset-failed wireplumber.service\nuser start wireplumber.service')" "sound is the user's own"
unit bluetooth failed failed 0 enabled; rm "$tmp/u/wireplumber.service"
check "$(STARTFAIL=1 run start bluetooth)" "{\"services\":[$(s bluetooth failed 0 start)],\"error\":\"it did not start\"}" "refused start"
check "$(CRASHES=1 run start bluetooth)" "{\"services\":[$(s bluetooth failed 0 start)],\"error\":\"it started and stopped again\"}" "crashes at once"
unit bluetooth inactive dead 0 disabled; calls > /dev/null
check "$(run start bluetooth)" "{\"services\":[$(s bluetooth off 0 '')],\"error\":\"it is not down\"}" "switched off stays off"
check "$(calls)" "" "switched off is not started"

# mobile data needs the phone service: with that one down, starting data would start it, and maybe the modem, again
rm "$tmp"/u/*
unit omamobile-sitd failed failed 0 enabled; unit omamobile-sit-data failed failed 0 enabled
check "$(run get)" "{\"services\":[$(s phone failed 0 reboot),$(s data failed 0 reboot)]}" "data with the phone service down"
check "$(run start data || true)" '{"error":"this service only starts with the phone"}' "data is not started without the phone service"
check "$(calls)" "" "nothing is started without the phone service"
unit omamobile-sitd active running 0 enabled
check "$(run get)" "{\"services\":[$(s phone ok 0 ''),$(s data failed 0 start)]}" "data with the phone service up"
check "$(run start data)" "{\"services\":[$(s phone ok 0 ''),$(s data ok 0 '')]}" "data starts on a running phone service"
check "$(calls)" "$(printf 'system reset-failed omamobile-sit-data.service\nsystem start omamobile-sit-data.service')" "only data is started"
rm "$tmp"/u/*

# refusals
unit omamobile-modem failed failed 0 enabled
check "$(run start modem || true)" '{"error":"this service only starts with the phone"}' "modem"
check "$(run start sshd || true)" '{"error":"unknown service"}' "other unit"
check "$(run start || true)" '{"error":"usage: get | start ID"}' "no id"
check "$(run stop bluetooth || true)" '{"error":"usage: get | start ID"}' "other verb"
check "$(calls)" "" "refusals change nothing"
check "$(DEAD=1 run get || true)" '{"error":"systemd did not answer"}' "no systemd"

# the polkit rule: these four units, start and reset-failed only, for someone at the phone
r=$src/vendor/polkit/50-omamobile-settings-services.rules
grep -qF '/^(NetworkManager|wpa_supplicant|bluetooth|omamobile-sit-data)\.service$/.test(action.lookup("unit"))' "$r" &&
  grep -qF '(action.lookup("verb") == "start" || action.lookup("verb") == "reset-failed")' "$r" &&
  grep -qF 'subject.local && subject.active && subject.isInGroup("wheel")' "$r" ||
  { echo "FAIL: polkit: the four units, start and reset-failed only, at the phone" >&2; exit 1; }
echo "services backend: ok"

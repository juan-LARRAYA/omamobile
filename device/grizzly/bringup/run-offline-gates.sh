#!/bin/sh
# SPDX-License-Identifier: MIT
# Run every offline gate for the D1 Composer frame/TE work in one place.
# No device, no signed artifact, no network. Exit 1 if any gate fails.
#
#   ./run-offline-gates.sh            the frame/TE gates
#   ./run-offline-gates.sh --all      also every other bring-up replay suite
#   ./run-offline-gates.sh --quick    skip the sanitizer-heavy codec suite
#
# The gates are structural: they cannot prove an electrical edge, a latched
# shadow update or visible scanout, and they do not replace the attended gate.
cd -- "$(dirname -- "$0")" || exit 1
quick=; [ "$1" = --quick ] && quick=1
failed=0
log=$(mktemp) || exit 1
trap 'rm -f "$log"' EXIT

gate() {
    name=$1; shift
    printf '== %s\n' "$name"
    if "$@" >"$log" 2>&1; then
        if [ -s "$log" ]; then tail -1 "$log" | sed 's/^/   /'; else echo "   clean"; fi
    else
        printf '   FAIL\n'; sed 's/^/   /' "$log" | tail -20
        failed=1
    fi
}

if command -v shellcheck >/dev/null 2>&1; then
    gate 'shell syntax'        shellcheck -s sh stock-composer-frame.sh
fi
gate 'initramfs delta check'   python3 check-initramfs-delta.py --self-test
gate 'v101 build validation' python3 test-v101-build.py
gate 'probe tables'            python3 check-frame-sites.py
gate 'probe registration'      python3 test-stock-composer-sites.py
gate 'transcript decision'     python3 check-te-decision.py --self-test
gate 'trial record shape'      python3 check-trials-record.py
gate 'decision end-to-end'     python3 test-stock-composer-decision.py
[ -n "$quick" ] || gate 'payload codec' python3 test-stock-composer-te-codec.py
gate 'exec trace replay'       python3 test-stock-composer-exec-trace.py
gate 'frame replay'            python3 test-stock-composer-frame.py
gate 'retention and relay'     python3 test-stock-composer-retain.py
gate 'relay budget'            python3 test-stock-composer-budget.py

if [ "$1" = --all ]; then
    for extra in test-dc9x00-latch.py test-dc9x00-overflow.py test-dc9x00-v95.py \
                 test-dc9x00-v98.py test-stock-nv-transport.py test-stock-return.py \
                 test-stock-ufs-shutdown.py test-stock-ufs-startup.py; do
        gate "$extra" python3 "$extra"
    done
    gate 'ufs uic timing' sh test-stock-ufs-uic-timing.sh
    gate 'ufs nop'        sh test-stock-ufs-nop.sh
    gate 'gates are live'  sh test-gates-are-live.sh
fi

if [ "$failed" = 0 ]; then
    echo "all executed offline gates passed"
else
    echo "offline gates FAILED"
fi
exit "$failed"

#!/bin/bash
# SPDX-License-Identifier: MIT
# Patch 0052 against the real omarchy-migrate (OMARCHY_PKG_ROOT, an extracted
# omarchy package): run the way Omarchy's login notice runs it, with nothing of
# omamobile-update in the environment, a migration the phone holds is marked
# and listed but not run, a harmless one runs once, and --pending still answers.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail() { printf 'not ok - %s\n' "$1" >&2; exit 1; }
pass() { printf 'ok - %s\n' "$1"; }
package_root=${OMARCHY_PKG_ROOT:?an extracted omarchy package}
[[ $(sed -n 's/^pkgver = //p' "$package_root/.PKGINFO") == 4.5.0-* ]] || { pass "migrations outside an update (0052) # SKIP not Omarchy 4.5"; exit 0; }
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT

mkdir -p "$t/omarchy/bin" "$t/omarchy/migrations" "$t/fake" "$t/home"
cp "$package_root/usr/bin/omarchy-migrate" "$t/omarchy/bin/"
(cd "$t/omarchy" && patch -p1 --fuzz=0 -s) <patches/0052-migrate-the-phone-holds-its-migrations-outside-an-update-too.patch \
  || fail "0052 applies to the real omarchy-migrate"
migrate=$t/omarchy/bin/omarchy-migrate
# The stand-in of this tree, not one installed on this machine
sed -i "s|^phone_migrate=/usr/lib/omamobile-omarchy/update-bin/|phone_migrate=$PWD/lib/update-bin/|" "$migrate"
grep -cF "phone_migrate=$PWD/lib/update-bin/omarchy-migrate" "$migrate" >/dev/null || fail "the hand-over points at this tree's stand-in"
printf 'echo "Harmless"\necho harmless >>"%s/ran"\n' "$t" >"$t/omarchy/migrations/1799999001.sh"
printf 'echo "Titlebars"\necho titlebars >>"%s/ran"\n' "$t" >"$t/omarchy/migrations/1791403310.sh"
printf 'echo "Boot"\necho boot >>"%s/ran"\n: mkinitcpio -P\n' "$t" >"$t/omarchy/migrations/1799999002.sh"
printf '#!/bin/bash\nexit 0\n' >"$t/fake/omarchy-notification-dismiss"
printf '#!/bin/bash\necho "sudo $*" >>"%s/sudo"; exit 1\n' "$t" >"$t/fake/sudo"
chmod +x "$t/fake/"*
printf '[options]\n[omamobile]\n[omarchy]\n' >"$t/pacman.conf"
run() {
  env -u OMAMOBILE_UPDATE -u OMAMOBILE_UPDATE_DIR -u OMAMOBILE_HOLD_MIGRATIONS -u OMARCHY_MIGRATION_STATE \
    HOME="$t/home" PATH="$t/fake:$PATH" OMARCHY_PATH="$t/omarchy" OMAMOBILE_REAL_BIN="$t/omarchy/bin" \
    OMAMOBILE_PACMAN_CONF="$t/pacman.conf" timeout 20 bash "$migrate" "$@"
}
state=$t/home/.local/state/omarchy/migrations
held=$t/home/.local/state/omamobile/update/held-migrations

[[ $(run --pending | wc -l) == 3 ]] || fail "--pending lists all three"
[[ ! -e $state && ! -e $held ]] || fail "--pending holds and marks nothing"
run --help | grep -c '^Usage: omarchy-migrate' >/dev/null || fail "--help answers"
rc=0; out=$(run 2>&1) || rc=$?
[[ $rc == 0 ]] || { printf '%s\n' "$out" >&2; fail "it ends well (exit $rc)"; }
[[ $(cat "$t/ran" 2>/dev/null) == harmless ]] || { printf '%s\n' "$out" >&2; fail "only the harmless migration runs, once"; }
[[ $(cut -f1 "$held" | sort | tr '\n' ' ') == '1791403310.sh 1799999002.sh ' ]] || fail "the two held ones are listed"
[[ -f $state/1791403310.sh && -f $state/1799999002.sh && -f $state/1799999001.sh ]] || fail "all three are marked"
rc=0; run --pending >/dev/null || rc=$?
[[ $rc == 1 ]] || fail "nothing is pending afterwards, so the notice stays away"
run >/dev/null 2>&1 || fail "a second run ends well"
[[ $(cat "$t/ran") == harmless ]] || fail "a second run runs nothing"
[[ ! -e $t/sudo ]] || fail "sudo isn't needed"
pass "Omarchy's login notice keeps the phone's migration holds (0052)"

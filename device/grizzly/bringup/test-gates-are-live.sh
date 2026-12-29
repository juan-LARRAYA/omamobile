#!/bin/sh
# SPDX-License-Identifier: MIT
# Mutation check: the gates must fail on real regressions, not just pass.
# Copies device/grizzly to a scratch tree, breaks one thing per case and
# requires the matching gate to go red. Nothing outside the copy changes.
set -eu
here=$(cd -- "$(dirname -- "$0")" && pwd)
dev=$(cd -- "$here/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$dev/." "$work/" || exit 1
cd "$work/bringup" || exit 1

fails=0
expect_fail() {
    label=$1; shift
    if "$@" >/dev/null 2>&1; then
        printf 'not caught: %s\n' "$label"
        fails=$((fails + 1))
    else
        printf 'caught:     %s\n' "$label"
    fi
}
expect_pass() {
    label=$1; shift
    if "$@" >/dev/null 2>&1; then
        printf 'ok:         %s\n' "$label"
    else
        printf 'regressed:  %s\n' "$label"
        fails=$((fails + 1))
    fi
}
restore() {
    cp "$dev/bringup/stock-composer-frame.sh" .
    cp "$dev/bringup/decode-stock-composer-te.py" .
    cp "$dev/bringup/test-stock-composer-budget.py" .
    cp "$dev/TRIALS-M1.md" ../TRIALS-M1.md
}

expect_pass "clean copy"                  python3 check-frame-sites.py
expect_pass "clean writer"                python3 test-stock-composer-sites.py

# A dropped site must break the audit and the writer rendering.
sed -i.bak '/^        wake drm_handle_vblank/d' stock-composer-frame.sh
expect_fail "dropped probe row"           python3 check-frame-sites.py
expect_fail "dropped row, writer"         python3 test-stock-composer-sites.py
restore

# Swapped argument order must break the audit.
sed -i.bak 's/a=%x20:x32 b=%x23:x32/b=%x20:x32 a=%x23:x32/' stock-composer-frame.sh
expect_fail "swapped probe args"          python3 check-frame-sites.py
restore

# A duplicated address must break the audit.
sed -i.bak 's/^        wake drm_handle_vblank+0x90/        wake drm_handle_vblank+0x74/' stock-composer-frame.sh
expect_fail "duplicate probe address"     python3 check-frame-sites.py
restore

# Reordering the decoder fields must break the codec/audit pairing.
sed -i.bak 's/comparisons$/comparisonsX/; s/reads$/comparisons/' decode-stock-composer-te.py
expect_fail "decoder field order"         python3 check-frame-sites.py
restore

# A shrunken budget must break the ceiling assertion.
sed -i.bak 's/^BUDGET = 7680/BUDGET = 1000/' test-stock-composer-budget.py
expect_fail "budget ceiling"              python3 test-stock-composer-budget.py
restore

# A trial id that goes backwards must be refused.
printf '\n###### Attended v1 bad order\nApproved. Fresh. Verified. Returned. Stock A.\n' \
    >> ../TRIALS-M1.md
expect_fail "trial id regression"          python3 check-trials-record.py
cp "$dev/TRIALS-M1.md" ../TRIALS-M1.md

# A count helper bypassing busybox must fail the writer test.
sed -i.bak 's/frame_tool wc -l/wc -l/g' stock-composer-frame.sh
expect_fail "count bypasses busybox"      python3 test-stock-composer-sites.py
restore

# Removing the ring-exists guard would arm over an existing ring.
python3 - <<'PY'
import pathlib
p = pathlib.Path("stock-composer-frame.sh")
s = p.read_text()
p.write_text(s.replace('[ ! -e "$composer_tracefs/events/grizzly_frame" ] &&',
                       '[ -e "$composer_tracefs/events/grizzly_frame" ] &&'))
PY
expect_fail "arm over existing ring"      python3 test-stock-composer-sites.py
restore

# Dropping the name readback would leave only the (weaker) count check.
python3 - <<'PY2'
import pathlib
p = pathlib.Path("stock-composer-frame.sh")
s = p.read_text()
start = s.index("    # A count alone would accept")
end = s.index("\n}", start)
p.write_text(s[:start] + s[end:])
PY2
expect_fail "name readback removed"       python3 test-stock-composer-sites.py
restore

# A decoder that loses a field the rule needs must fail the checker's self-test.
sed -i.bak 's/ flags / /' decode-stock-composer-te.py
expect_fail "decoder loses a needed field" python3 check-te-decision.py --self-test
restore

# Ignoring unchanged-size data corruptions must break archive verification.
sed -i.bak 's/hashlib.sha256(body).digest()/len(body)/' check-initramfs-delta.py
expect_fail "same-size content ignored" python3 check-initramfs-delta.py --self-test
cp "$dev/bringup/check-initramfs-delta.py" .

# A parser blind to detail rows must fail the end-to-end decision test.
sed -i.bak 's/if line.startswith(b"TE "):/if False:/' check-te-decision.py
expect_fail "detail rows unparsed"        python3 test-stock-composer-decision.py
cp "$dev/bringup/check-te-decision.py" .

sed -i.bak 's/if cpus.setdefault(time, cpu) != cpu:/if False:/' check-te-decision.py
expect_fail "tie rule removed"            python3 check-te-decision.py --self-test
cp "$dev/bringup/check-te-decision.py" .

# Establish that all decision inputs pass before changing any checker.
python3 test-stock-composer-decision.py
sed -i.bak 's/"cut=0" not in frame\[4\].split()/False/' check-te-decision.py
expect_fail "clipped frame accepted"      python3 test-stock-composer-decision.py

cp "$dev/bringup/check-te-decision.py" .

# Isolate each mutation. A missing target or broken copy cannot count as a catch.
mutate_decision() {
    python3 - "$1" "$2" <<'PYM'
import pathlib, sys
p = pathlib.Path("check-te-decision.py")
s = p.read_text()
old, new = sys.argv[1:]
assert s.count(old) == 1 and old != new, old
compile(s.replace(old, new), str(p), "exec")
p.write_text(s.replace(old, new))
PYM
    expect_fail "$3" python3 "$4" ${5:+"$5"}
    cp "$dev/bringup/check-te-decision.py" .
}
mutate_decision '0x78' '0xf8' 'clipping hides failed get' check-te-decision.py --self-test
mutate_decision 'match[3].decode() not in SITES' 'False' 'invented site accepted' test-stock-composer-decision.py
mutate_decision 'line.split(" ", 3)[3]' 'line' 'retain row prefix kept' test-stock-composer-decision.py
mutate_decision 'row.get("result")' 'row["result"]' 'missing TE result crashes' test-stock-composer-decision.py

python3 test-stock-composer-budget.py
sed -i.bak 's/strlen(line) > 232/strlen(line) > 233/' stock-composer-retain.c
grep -q 'strlen(line) > 233' stock-composer-retain.c
expect_fail "oversize retention row accepted" python3 test-stock-composer-budget.py
cp "$dev/bringup/stock-composer-retain.c" .

if [ "$fails" -ne 0 ]; then
    printf '%d mutation(s) not caught\n' "$fails"
    exit 1
fi
printf 'all mutations caught\n'

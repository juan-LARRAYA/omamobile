#!/bin/sh
# SPDX-License-Identifier: MIT
# Fake tracefs only. No kernel changes or device access.
set -eu
bb=${BUSYBOX:-busybox}
command -v "$bb" >/dev/null || { echo "skip: busybox not found"; exit 0; }
here=$(dirname "$0")
. "$here/stock-ufs-uic-trace.sh"
. "$here/stock-ufs-nop.sh"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
ufs_nop=yes ufs_irq_timing=yes ufs_delivery=yes ufs_shutdown=no
ufs_trace_mount=$dir ufs_trace_instance=$dir/instance
ufs_trace_events=$ufs_trace_instance/events
stock_inventory_log() { echo "$*"; }
mock() {
    case $1 in
        uname) echo 6.12.81-android16-6-gf5369e7496cb-ab16467452-4k ;;
        awk) [ "$3" = /proc/modules ] ;;
        *) return 1 ;;
    esac
}
ufs_trace_bb=mock
mkdir -p "$ufs_trace_instance/options"
echo '[mono]' > "$ufs_trace_instance/trace_clock"
touch "$dir/kprobe_events"
for path in irq_gia/gia_irq_handler_entry irq_gia/gia_irq_handler_exit \
    irq_gia/gia_domain_map irq_gia/gia_irq_unmask irq/irq_handler_entry power/cpu_idle; do
    mkdir -p "$ufs_trace_events/$path"
    touch "$ufs_trace_events/$path/format"
done
for n in $(awk '$1=="stock_ufs_uic_add" {print $2}' "$here/stock-ufs-nop.sh"); do
    mkdir -p "$ufs_trace_events/grizzly_uic/$n"
    echo "$n 1 0" >> "$dir/kprobe_profile"
done
ufs_uic_probes=
stock_ufs_uic_trace_enable
test "$(wc -l < "$dir/kprobe_events")" -eq 21
grep -qx 'kind == 0' "$ufs_trace_events/grizzly_uic/nop_attempt/filter"
grep -qx 0 "$ufs_trace_instance/options/overwrite"
ufs_trace_bb=$bb
row() {
    printf ' private-task-1 [%03d] d.... 2.%06d: %s: %s\n' "$1" "$at" "$2" "$3"
    at=$((at+1))
}
probe() { row "$cpu" "nop_$1" "(private-site) $2"; }
start() {
    at=100000 cpu=6
    row 0 gia_domain_map 'dev_name=private@3c272040, virq=99, hwirq=26'
    probe begin timeout=50
}
send() {
    probe attempt 'kind=0 tag=3 timeout=50 mcq=0'
    probe ring mask=0x8
    probe sent tag=3
    row 0 cpu_idle 'state=4294967295 cpu_id=0'
}
parent() {
    cpu=0
    row 0 gia_irq_handler_entry 'dev_name=private@3c272040, hwirq=410, virq=88'
    row 0 irq_handler_entry 'irq=99 name=ufshcd'
    probe enter irq=99
    probe first status=0x1
    probe status 'status=0x1 enable=0x171ef5'
    probe ack pending=0x1
    probe poll "doorbell=$1"
    probe done "completed=$2"
    if [ "$2" = 0x8 ]; then probe complete tag=3; fi
    probe exit handled=1
    row 0 gia_irq_handler_exit 'dev_name=private@3c272040, hwirq=410, virq=88'
    cpu=6
}
expire() {
    at=$((at+52000))
    probe wait remaining=0
}
clear_attempt() {
    probe clear tag=3
    probe cleared ret=0
    probe outstanding shifted=0x1
    probe result ret=-11
}
success() {
    send
    parent 0x0 0x8
    probe wait remaining=10
    probe result ret=0
    probe end ret=0
}
replay() {
    count=$(wc -l < "$dir/rows")
    printf '# entries-in-buffer/entries-written: %d/%d\n' "$count" "$count" > "$ufs_trace_instance/trace"
    cat "$dir/rows" >> "$ufs_trace_instance/trace"
    stock_ufs_uic_trace_dump > "$dir/log"
}
reject() {
    if replay; then echo 'accepted bad NOP trace' >&2; exit 1; fi
}
{ start; success; } > "$dir/good"
cp "$dir/good" "$dir/rows"
replay
grep -q 'attempts=1 leaf=99 malformed=0 lost=0 complete=1' "$dir/log"
grep -q 'part=pre_parent .*exit=1' "$dir/log"
grep -q 'part=post_parent' "$dir/log"
if grep -q private "$dir/log"; then exit 1; fi
for edit in '/nop_begin/d' '/nop_end/d' '/nop_wait/d' '/nop_complete/d' '/nop_enter/d' \
    '/nop_status/d' '/nop_ack/d' '/nop_ack/s/pending=0x1/pending=0x0/' '/nop_poll/d' '/nop_done/d' '/nop_sent/s/tag=3/tag=4/' 's/doorbell=0x0/doorbell=0x8/' \
    '/gia_irq_handler_exit/d' 's/irq=99 name/irq=98 name/' '/nop_end/s/ret=0/ret=-11/'; do
    sed "$edit" "$dir/good" > "$dir/rows"
    reject
done
# Late service before clear. The waiter takes its one-tick recheck.
{
    start; send; expire
    row 0 irq_handler_entry 'irq=44 name=private'
    parent 0x0 0x8
    probe clear tag=3
    probe cleared ret=0
    probe outstanding shifted=0x0
    probe recheck remaining=1
    probe result ret=0
    probe end ret=0
} > "$dir/rows"
replay
grep -q 'part=expired_wait .*irq=1' "$dir/log"
# Doorbell still set in the handler, then a retry using the same tag.
{ start; send; parent 0x8 0x0; expire; clear_attempt; success; } > "$dir/rows"
replay
grep -q 'attempt=1 nop_poll doorbell=0x8' "$dir/log"
grep -q 'attempt=2 nop_complete tag=3' "$dir/log"
# A failed clear can terminate verification early with ETIMEDOUT.
{
    start; send; expire
    probe clear tag=3
    probe cleared ret=-110
    probe clear_error shifted=0x1
    probe result ret=-110
    probe end ret=-110
} > "$dir/rows"
replay
sed -i '1s@/[0-9]*$@/999@' "$ufs_trace_instance/trace"
if stock_ufs_uic_trace_dump > "$dir/log"; then exit 1; fi
# Silence through all attempts is valid evidence, not proof of a stall.
{
    start
    for i in 1 2 3 4 5 6 7 8 9 10; do send; expire; clear_attempt; done
    probe end ret=-11
} > "$dir/rows"
replay
grep -q 'attempts=10 .*complete=1' "$dir/log"
parent 0x0 0x0 >> "$dir/rows"
replay
grep -q 'attempt=0 nop_poll doorbell=0x0' "$dir/log"
echo 'CPU:0 [LOST EVENTS]' >> "$dir/rows"
reject
sed -e 's/mcq=0/mcq=1/' -e 's/nop_ring: (private-site) mask=0x8/nop_queue: (private-site) tail=4/' \
    -e '/nop_poll/d' -e '/nop_done/d' "$dir/good" > "$dir/rows"
replay
cp "$dir/good" "$dir/rows"
sed -i 's/^nop_wait 1 0/nop_wait 1 1/' "$dir/kprobe_profile"
reject
stock_ufs_uic_trace_remove
test "$(grep -c '^-:grizzly_uic/' "$dir/kprobe_events")" -eq 21
echo 'NOP OUT replay, retry, loss and cleanup checks passed'

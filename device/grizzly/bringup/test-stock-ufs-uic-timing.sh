#!/bin/sh
# SPDX-License-Identifier: MIT
# Exercise the exporter with synthetic tracefs files only.
set -eu
bb=${BUSYBOX:-busybox}
command -v "$bb" >/dev/null || { echo "skip: busybox not found"; exit 0; }
# shellcheck source=stock-ufs-uic-trace.sh
. "$(dirname "$0")/stock-ufs-uic-trace.sh"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
ufs_trace_mount=$dir
ufs_trace_instance=$dir
ufs_trace_bb=$bb
ufs_irq_timing=yes
ufs_uic_probes=$(awk '$1 == "stock_ufs_uic_add" && $2 !~ /^uic_(signal|signalled|resumed)$/ {print $2}' "$(dirname "$0")/stock-ufs-uic-trace.sh")
for name in $ufs_uic_probes; do
    echo "$name 1 0"
done > "$dir/kprobe_profile"
stock_inventory_log() { echo "$*"; }
lane='cmd=2 arg1=0x15600000'
event() {
    echo "  private-task-1 [003] d.... $1: uic_$2: (private-site) $3"
}
begin_lane() {
    event 2.650614 dispatch "$lane arg2=0x0 arg3=0x2"
    event 2.650623 sent "$lane arg2=0x0 arg3=0x2"
}
finish_lane() {
    if [ "$2" = -110 ]; then event "$1" expired "$lane"; fi
    for point in wait_lock clear cleared read_result; do
        event "$1" "$point" "$lane ret=$2"
    done
}
handler() {
    event "$1" enter 'irq=99'
    event "$1" before_is 'budget=32'
    event "$2" first_is 'status=0x400'
    command=$lane
    if [ "$3" = absent ]; then command='cmd=0 arg1=0x0'; fi
    event "$2" irq "status=0x400 enable=0x470 $command"
    event "$2" before_ack 'status=0x400 pending=0x400'
    for point in after_ack lock locked "$3"; do
        event "$2" "$point" 'pending=0x400'
    done
    if [ "$3" = present ]; then
        event "$2" reply "$lane arg2=0x0 arg3=0x0"
        event "$2" exit 'handled=1'
    else
        event "$2" exit 'handled=0'
    fi
}
replay() {
    count=$(wc -l < "$dir/rows")
    printf '# entries-in-buffer/entries-written: %d/%d\n' "$count" "$count" > "$dir/trace"
    cat "$dir/rows" >> "$dir/trace"
    stock_ufs_uic_trace_dump > "$dir/result"
}
reject() {
    if replay; then echo 'accepted incomplete capture' >&2; exit 1; fi
}
{
    begin_lane
    handler 2.650630 2.650640 present
    finish_lane 2.650660 0
} > "$dir/rows"
replay
grep -q 'cpu=003 uic_present' "$dir/result"
grep -q 'complete=1' "$dir/result"
if grep -q private "$dir/result"; then exit 1; fi
{
    begin_lane
    finish_lane 3.164027 -110
    handler 3.579460 3.579474 absent
} > "$dir/rows"
replay
grep -q '3.579460 cpu=003 uic_enter' "$dir/result"
grep -q 'uic_absent pending=0x400' "$dir/result"
{
    begin_lane
    event 2.650630 enter 'irq=99'
    event 2.650631 before_is 'budget=32'
    finish_lane 3.164027 -110
    handler 2.650630 3.579474 absent | tail -n +3
} > "$dir/rows"
replay
grep -q '2.650630 cpu=003 uic_enter' "$dir/result"
grep -q '3.579474 cpu=003 uic_first_is' "$dir/result"
echo 'CPU:3 [LOST EVENTS]' >> "$dir/rows"
reject
begin_lane > "$dir/rows"
reject
finish_lane 3.164027 -110 >> "$dir/rows"
echo 'unparsed' >> "$dir/rows"
reject
{
    begin_lane
    i=0
    while [ "$i" -lt 14 ]; do
        handler 2.650630 2.650640 present
        i=$((i+1))
    done
    finish_lane 2.650660 0
} > "$dir/rows"
reject
grep -q 'complete=0' "$dir/result"
{ begin_lane; handler 2.650630 2.650640 present; finish_lane 2.650660 0; } > "$dir/rows"
# The parent is shared. Only a same-CPU chain through the mapped action
# qualifies. The virtual numbers deliberately differ from the v63 boot.
ufs_delivery=yes
# Preserve a late reply through normal export after the inventory wait.
echo 1 > "$dir/tracing_on"
ufs_trace_state=instance
if stock_ufs_delivery_freeze; then exit 1; fi
grep -qx 1 "$dir/tracing_on"
ufs_trace_state=running
stock_ufs_delivery_freeze
grep -qx 0 "$dir/tracing_on"
ufs_trace_events=$dir/events
for path in irq_gia/gia_irq_handler_entry irq_gia/gia_irq_handler_exit \
    irq_gia/gia_domain_map irq_gia/gia_irq_unmask irq/irq_handler_entry power/cpu_idle; do
    mkdir -p "$ufs_trace_events/$path"
    touch "$ufs_trace_events/$path/format"
done
stock_ufs_delivery_enable > "$dir/arm"
grep -q 'hwirq == 26' "$ufs_trace_events/irq_gia/gia_domain_map/filter"
grep -q 'CPU == 0 || name == "ufshcd"' "$ufs_trace_events/irq/irq_handler_entry/filter"
grep -q 'cpu_id == 0' "$ufs_trace_events/power/cpu_idle/filter"
test "$(find "$ufs_trace_events" -name enable | wc -l)" -eq 6
# Inspect the actual probe filters without accessing live tracefs.
(
    mock_kernel() {
        case $1 in
            uname) echo 6.12.81-android16-6-gf5369e7496cb-ab16467452-4k ;;
            awk) [ "$3" = /proc/modules ] ;;
            *) return 1 ;;
        esac
    }
    ufs_trace_bb=mock_kernel
    ufs_trace_mount=$dir/mock
    mkdir -p "$ufs_trace_mount" "$dir/options"
    touch "$ufs_trace_mount/kprobe_events"
    echo '[mono]' > "$dir/trace_clock"
    for name in $ufs_uic_probes; do mkdir -p "$ufs_trace_events/grizzly_uic/$name"; done
    for path in sched/sched_switch sched/sched_wakeup sched/sched_waking sched/sched_migrate_task irq/irq_handler_exit; do
        mkdir -p "$ufs_trace_events/$path"
        touch "$ufs_trace_events/$path/format"
    done
    for name in uic_signal uic_signalled uic_resumed; do mkdir -p "$ufs_trace_events/grizzly_uic/$name"; done
    ufs_mode=irq-timing-v5
    stock_ufs_delivery_enable > "$dir/optional"
    test "$ipi_mask" = 0
    test "$pm_mask" = 0
    ufs_mode=
    for path in rpm/rpm_suspend rpm/rpm_resume rpm/rpm_return_int ipi/ipi_send_cpu ipi/ipi_entry ipi/ipi_exit power/cpu_idle_miss; do
        mkdir -p "$ufs_trace_events/$path"
        touch "$ufs_trace_events/$path/format"
    done
    for mode in standalone shutdown combined; do
        ufs_shutdown=yes ufs_combined=no
        case $mode in
            standalone) ufs_shutdown=no ;;
            combined) ufs_combined=yes ufs_mode=irq-timing-v5 ;;
        esac
        ufs_uic_probes=
        stock_ufs_uic_trace_enable > "$dir/armed"
        for name in dispatch sent read_result reply expired wait_lock clear cleared; do
            filter=$ufs_trace_events/grizzly_uic/uic_$name/filter
            if [ "$mode" != shutdown ]; then
                grep -Fq 'cmd == 2 && (arg1 == 0x15800000 || arg1 == 0x15600000)' "$filter"
            else
                grep -Fq 'cmd == 2 && arg1 == 0x15600000' "$filter"
                if grep -q 0x15800000 "$filter"; then exit 1; fi
            fi
        done
        if [ "$mode" = combined ]; then
            test "$ipi_mask" = 15
            test "$pm_mask" = 7
            for point in rpm_suspend rpm_resume rpm_return_int; do
                filter=$ufs_trace_events/rpm/$point/filter
                grep -Fq 'common_pid == 0 && ((CPU == 0 && name == "genpd:0:cpu0") || (CPU == 6 && name == "genpd:0:cpu6"))' "$filter"
                if [ "$point" != rpm_return_int ]; then grep -q 'flags == 4' "$filter"; fi
            done
            grep -qx 'cpu == 6' "$ufs_trace_events/ipi/ipi_send_cpu/filter"
            grep -qx 'CPU == 6' "$ufs_trace_events/ipi/ipi_entry/filter"
            grep -qx 'CPU == 6' "$ufs_trace_events/ipi/ipi_exit/filter"
            grep -qx 'cpu_id == 6' "$ufs_trace_events/power/cpu_idle_miss/filter"
            grep -q 'CPU == 6' "$ufs_trace_events/sched/sched_switch/filter"
            grep -q 'target_cpu == 6' "$ufs_trace_events/sched/sched_waking/filter"
            grep -q 'pending & 0x400' "$ufs_trace_events/grizzly_uic/uic_signalled/filter"
        fi
        stock_ufs_uic_trace_remove
    done
)
rm "$ufs_trace_events/power/cpu_idle/format"
if stock_ufs_delivery_enable; then exit 1; fi
route() {
    echo "  private-task-1 [003] d.... $1: gia_$2: dev_name=hsios_multicast_aggr_2@3c272040, $3"
}
delivery_rows() {
    route 2.600000 domain_map 'virq=99, hwirq=26'
    route 2.610000 irq_unmask 'hwirq=26, virq=99'
    begin_lane
    echo '  private-task-1 [000] d.... 2.650624: cpu_idle: state=4294967295 cpu_id=0'
    echo '  private-task-1 [000] d.... 2.650625: irq_handler_entry: irq=44 name=private'
    if [ "$1" = absent ]; then
        finish_lane 3.164027 -110
        echo '  private-task-1 [000] d.... 3.400000: irq_handler_entry: irq=45 name=private'
        at=3.579460
    else
        at=2.650630
    fi
    route "$at" irq_handler_entry 'hwirq=410, virq=88'
    echo "  private-task-1 [003] d.... $at: irq_handler_entry: irq=99 name=ufshcd"
    handler "$at" "$at" "$1"
    route "$at" irq_handler_exit 'hwirq=410, virq=88'
    if [ "$1" = present ]; then finish_lane 2.650660 0; fi
}
delivery_rows present > "$dir/rows"
replay
grep -q 'delivery leaf=99 paired=1 closed=1' "$dir/result"
grep -q 'kind=idle count=1' "$dir/result"
grep -q 'kind=other_irq count=1 .*gap_us=35' "$dir/result"
if grep -q private "$dir/result"; then exit 1; fi
# v81 reported identical totals when the middle idle event moved
# across parent entry. v82 must attribute it to the correct side.
for variant in 1 2; do
    delivery_rows present | awk -v v="$variant" '
        /: cpu_idle:/ {
            print
            sub("2.650624", "2.650626")
            sub("4294967295", "1")
            mid=$0
            sub("2.650626", "2.650655")
            sub("state=1", "state=4294967295")
            last=$0
            next
        }
        /gia_irq_handler_entry:/ && v==1 {print mid}
        /uic_wait_lock:/ {
            if (v==2) {sub("2.650626", "2.650651",mid); print mid}
            print last
        }
        {print}
    ' > "$dir/rows"
    replay
    grep 'cpu0 lane=' "$dir/result" > "$dir/total$variant"
    grep -q "part=pre_parent idle_start=unknown duration_us=7 irq=1 enter=$((2-variant)) exit=1" "$dir/result"
    grep -q "part=post_parent .*duration_us=30 irq=0 enter=$((variant-1)) exit=1" "$dir/result"
done
cmp "$dir/total1" "$dir/total2"
grep -q 'part=pre_parent .*first_us=1 last_us=2 gap_us=5' "$dir/result"
grep -q 'part=post_parent idle_start=awake .*first_us=21 last_us=25 gap_us=21' "$dir/result"

# Track idle before send. A parent exit from the preceding command
# can interleave with dispatch and must not serve as this boundary.
{
    echo '  private-task-1 [000] d.... 2.500000: cpu_idle: state=0 cpu_id=0'
    delivery_rows present | awk '
        /uic_dispatch:/ {
            s=$0
            sub("uic_dispatch: .*","gia_irq_handler_exit: dev_name=3c272040, hwirq=410, virq=88",s)
            print
            print s
            next
        }
        {print}
    '
} > "$dir/rows"
replay
grep -q 'uic_sent .*idle_state=0 state_age_us=150623 entry_age_us=150623' "$dir/result"
grep -q 'part=pre_parent idle_start=0 duration_us=7' "$dir/result"
grep -q 'part=pre_parent .*requested_us=1 outside_us=6 unknown_us=0' "$dir/result"
grep -q 'part=post_parent .*requested_us=0 outside_us=30 unknown_us=0' "$dir/result"
grep -q 'part=post_parent .*first_us=-1 last_us=-1 gap_us=30' "$dir/result"

# Different intervals hidden by the same eight-edge tail. Keep the
# count, first/last timestamps, maximum gap and visible edges fixed.
for variant in 1 2; do
    delivery_rows present | awk -v variant="$variant" '
        /uic_dispatch:/ { print "  task-1 [000] d.... 2.650610: cpu_idle: state=1 cpu_id=0" }
        /cpu_idle:/ {
            for (i=1; i<=12; i++) {
                t=623+int((i+1)/2)
                if (i==2 && variant==2) t++
                printf "  task-1 [000] d.... 2.650%03d: cpu_idle: state=%s cpu_id=0\n", t, (i%2 ? "4294967295" : "1")
            }
            next
        }
        /irq=44 name=/ { next }
        {print}
    ' > "$dir/rows"
    replay
    grep 'edges .*part=pre_parent' "$dir/result" > "$dir/edges$variant"
    grep -q "part=pre_parent .*requested_us=$((8-variant)) outside_us=$((variant-1)) unknown_us=0" "$dir/result"
done
cmp "$dir/edges1" "$dir/edges2"

delivery_rows absent > "$dir/good"
cp "$dir/good" "$dir/rows"
replay
grep -q 'kind=other_irq count=2 .*after_expiry=1' "$dir/result"
grep -q 'gia_irq_handler_exit' "$dir/result"
grep -q 'part=pre_parent .*duration_us=513404 irq=1 enter=0 exit=1' "$dir/result"
grep -q 'part=expired_wait .*duration_us=415433 irq=1 .*first_us=235973 last_us=235973 gap_us=235973' "$dir/result"
grep -q 'part=post_parent .*duration_us=0 irq=0' "$dir/result"
grep -q 'part=pre_parent .*requested_us=0 outside_us=513403 unknown_us=1' "$dir/result"
grep -q 'part=expired_wait .*requested_us=0 outside_us=415433 unknown_us=0' "$dir/result"
grep -q 'part=post_parent .*requested_us=0 outside_us=0 unknown_us=0' "$dir/result"
grep -q 'part=pre_parent expired=0 exit=1@2.650624 enter=unknown irq=2@2.650625:44 omitted=0 exit:1@2.650624 irq:2@2.650625:44$' "$dir/result"
grep -q 'part=expired_wait expired=1 exit=unknown enter=unknown irq=1@3.400000:45' "$dir/result"
# Equal timestamps retain trace order. A long burst after expiry
# must neither evict the earlier phase nor lose the last idle edges.
awk '
    /irq=45 name=/ {
        prefix="  private-task-1 [000] d.... 3.400000: "
        print prefix "cpu_idle: state=1 cpu_id=0"
        print prefix "cpu_idle: state=4294967295 cpu_id=0"
        for (i=0;i<30000;i++) print $0
        next
    }
    {print}
' "$dir/good" > "$dir/rows"
replay
grep -q 'part=pre_parent expired=0 exit=1@2.650624 enter=unknown irq=2@2.650625:44' "$dir/result"
grep -q 'part=expired_wait expired=1 exit=2@3.400000 enter=1@3.400000:1 irq=30002@3.400000:45 omitted=29994 irq:29995@3.400000:45 .* irq:30002@3.400000:45$' "$dir/result"
test "$(grep -c 'UFS UIC edges ' "$dir/result")" -eq 3
if grep -q private "$dir/result"; then exit 1; fi
for edit in '/uic_sent/s/2.650623/2.650629/' '/uic_expired/d'; do
    sed "$edit" "$dir/good" > "$dir/rows"
    reject
done
# Parent and action arrive before expiry, but the IS read returns late.
# Post-parent activity must start at parent entry, even before the leaf.
{
    route 2.600000 domain_map 'virq=99, hwirq=26'
    begin_lane
    route 2.650630 irq_handler_entry 'hwirq=410, virq=88'
    echo '  private-task-1 [000] d.... 2.650631: irq_handler_entry: irq=45 name=private'
    echo '  private-task-1 [003] d.... 2.650632: irq_handler_entry: irq=99 name=ufshcd'
    event 2.650633 enter 'irq=99'
    event 2.650634 before_is 'budget=32'
    finish_lane 3.164027 -110
    echo '  private-task-1 [000] d.... 3.164027: cpu_idle: state=2 cpu_id=0'
    handler 2.650633 3.579474 absent | tail -n +3
    route 3.579475 irq_handler_exit 'hwirq=410, virq=88'
} > "$dir/rows"
replay
grep -q 'part=pre_parent .*duration_us=7 irq=0' "$dir/result"
grep -q 'part=post_parent .*duration_us=928844 irq=1 .*first_us=1 last_us=513397 gap_us=513396' "$dir/result"
grep -q 'part=post_parent .*requested_us=415447 outside_us=0 unknown_us=513397 expiry_us=513397 before_us=0,0,513397' "$dir/result"
grep -q 'part=post_parent expired=0 exit=unknown enter=unknown irq=1@2.650631:45' "$dir/result"
grep -q 'part=post_parent expired=1 exit=unknown enter=1@3.164027:2 irq=unknown' "$dir/result"
if grep -q 'part=expired_wait' "$dir/result"; then exit 1; fi

for extra in unmatched overlap; do
    {
        route 3.410000 irq_handler_entry 'hwirq=410, virq=88'
        if [ "$extra" = unmatched ]; then route 3.420000 irq_handler_exit 'hwirq=410, virq=88'; fi
    } > "$dir/extra"
    sed "/irq=45 name=private/r $dir/extra" "$dir/good" > "$dir/rows"
    reject
done
for edit in '/gia_irq_handler_entry/d' '/gia_irq_handler_exit/d' '/gia_domain_map/d; /gia_irq_unmask/d' \
    's/irq=99 name=ufshcd/irq=98 name=ufshcd/' '/name=ufshcd/s/003/002/' \
    's/hwirq=410/hwirq=411/' 's/hwirq=26/hwirq=27/' '/uic_absent/d' '/uic_exit/d'; do
    sed "$edit" "$dir/good" > "$dir/rows"
    reject
done
{
    delivery_rows present
    delivery_rows present | sed 's/ 2\./ 3./g'
} > "$dir/rows"
replay
grep -q 'paired=2 closed=2' "$dir/result"
grep -q 'lane=2 kind=other_irq count=1' "$dir/result"
grep -q 'uic_sent .*idle_state=-2 state_age_us=-1 entry_age_us=-1' "$dir/result"
grep -q 'uic_sent .*idle_state=-1 state_age_us=999999 entry_age_us=-1' "$dir/result"
# An idle event tied with send belongs to the prefix only if ordered first.
for state in 0 4294967295; do
    delivery_rows present | awk -v state="$state" '
        /uic_sent:/ {
            print "  task-1 [000] d.... 2.650553: cpu_idle: state=1 cpu_id=0"
            print "  task-1 [000] d.... 2.650623: cpu_idle: state=" state " cpu_id=0"
        }
        {print}' > "$dir/rows"
    replay
    if [ "$state" = 0 ]; then
        grep -q 'idle_state=0 state_age_us=0 entry_age_us=0' "$dir/result"
    else
        grep -q 'idle_state=-1 state_age_us=0 entry_age_us=70' "$dir/result"
    fi
done
{ delivery_rows present; delivery_rows present; } > "$dir/rows"
reject
# Both startup selectors, then a later pair. An early timeout may
# prevent the second selector from being issued at all.
block() {
    delivery_rows "$2" | sed "s/0x15600000/0x${1}0000/g; s/ 2\\./ $3./g; s/ 3\\./ $(( $3+1 ))./g"
}
block 1580 absent 2 > "$dir/rows"
replay
grep -q 'lane=1 .*attr=0x1580 occurrence=1' "$dir/result"
{ block 1580 present 2; block 1560 absent 4; } > "$dir/rows"
replay
grep -q 'lane=2 .*attr=0x1560 occurrence=1' "$dir/result"
{ block 1580 present 2; block 1560 present 4; block 1580 present 6; block 1560 present 8; } > "$dir/good"
cp "$dir/good" "$dir/rows"
replay
test "$(grep -c 'UFS UIC phase lane=' "$dir/result")" -eq 8
test "$(grep -c 'UFS UIC edges lane=' "$dir/result")" -eq 8
grep -q 'edges lane=4 attr=0x1560 occurrence=2 part=pre_parent expired=0 exit=1@8.650624' "$dir/result"
grep -q 'phase lane=3 attr=0x1580 occurrence=2 part=pre_parent' "$dir/result"
grep -q 'lane=4 .*attr=0x1560 occurrence=2' "$dir/result"
# Pass the verified dual-lane mapping into the shutdown filters below.
cp "$dir/result" "$dir/plain"
ufs_shutdown=yes ufs_combined=yes
unset ufs_shutdown_leaf
replay
[ "$ufs_shutdown_leaf" = 99 ]
awk '
    $1!="UFS86" || $2!=NR || ended || length($0)>920 { exit 1 }
    {
        n=$4
        ended=($3=="end")
        sub(/^UFS86 [0-9]+ (data|end) [0-9]+ /,"")
        if (length($0)>870 || !sub(/[|]$/,"")) exit 1
        count=split($0,a,/[|]/)
        for (i=1;i<=count;i++) print "UFS UIC " a[i]
        total+=count
        if (total!=n) exit 1
    }
    END { if (!ended || NR<2) exit 1 }
' "$dir/result" > "$dir/unpacked"
cmp "$dir/plain" "$dir/unpacked"
if stock_ufs_start_row 'a|b' || stock_ufs_start_row "$(printf '%0870d' 0)"; then exit 1; fi
ufs_combined=no ufs_shutdown=no
echo 'combined startup roundtrip passed'
for edit in '/uic_sent/d' '/uic_irq/d' '/uic_reply/s/0x15600000/0x15800000/' \
    '/uic_reply/d' '/uic_read_result/s/0x15800000/0x15600000/' '/gia_irq_handler_exit/d'; do
    sed "$edit" "$dir/good" > "$dir/rows"
    reject
done

# Space the windows apart, then overflow the budget inside each wait.
noise() {
    awk -v point="$1" -v count="$2" -v tail="$3" '
        $0 ~ point {
            s=$0
            sub(point ": .*", "uic_before_is: (site) budget=32", s)
            for (i=0; i<count; i++) print s
        }
        { print }
        END { for (i=0; i<tail; i++) print s }
    ' "$dir/good" > "$dir/rows"
}
noise uic_dispatch 32 16
replay
grep -q 'selected=144 .*lanes=4 complete=1' "$dir/result"
for k in uic_sent uic_dispatch uic_irq uic_reply uic_read_result gia_irq_handler_exit; do
    test "$(grep -c " $k " "$dir/result")" -eq 4
done
noise uic_sent 80 0
reject
# v90 keeps the combined fixture and adds only startup waiter evidence.
(
    ufs_mode=irq-timing-v5
    ufs_combined=yes ufs_shutdown=yes
    ufs_uic_probes="$ufs_uic_probes uic_signal uic_signalled uic_resumed"
    for probe in uic_signal uic_signalled uic_resumed; do echo "$probe 1 0"; done >> "$dir/kprobe_profile"
    delivery_rows present | awk '
        /uic_dispatch:|uic_sent:|uic_wait_lock:|uic_clear|uic_read_result:/ {sub(/003/,"006")}
        /uic_wait_lock:/ {print "  task-1 [006] d.... 2.650659: uic_resumed: (site) cmd=2 arg1=0x15600000 left=110"}
        {print}
        /uic_sent:/ {print "  task-1 [006] d.... 2.650623: sched_switch: prev_comm=private prev_pid=1 prev_prio=120 prev_state=D ==> next_comm=private next_pid=2 next_prio=120"}
        /uic_reply:/ {
            print "  task-2 [003] d.... 2.650630: uic_signal: (site) cmd=2 arg1=0x15600000"
            print "  task-2 [003] d.... 2.650630: sched_waking: comm=private pid=1 prio=120 target_cpu=006"
            print "  task-2 [003] d.... 2.650630: sched_wakeup: comm=private pid=2 prio=120 target_cpu=006"
            print "  task-2 [003] d.... 2.650630: sched_wakeup: comm=private pid=1 prio=120 target_cpu=006"
            print "  task-2 [003] d.... 2.650630: uic_signalled: (site) cmd=2 arg1=0x15600000 pending=0x400"
            print "  task-2 [006] d.... 2.650630: cpu_idle: state=4294967295 cpu_id=6"
            print "  task-2 [006] d.... 2.650630: irq_handler_entry: irq=22 name=private"
            print "  task-2 [006] d.... 2.650630: irq_handler_exit: irq=22 ret=handled"
            print "  task-2 [006] d.... 2.650630: sched_switch: private:2 [120] R ==> private:1 [120]"
        }
    ' > "$dir/wait"
    ipi_mask=15
    awk '
        {print}
        /sched_waking:/ {
            print "  task-2 [000] d.... 2.650630: ipi_send_cpu: cpu=6 callsite=private callback=private"
        }
        /cpu_idle: .*cpu_id=6/ {
            print "  task-2 [006] d.... 2.650630: cpu_idle_miss: cpu_id=6 state=1 type=above"
        }
        /irq_handler_entry: irq=22/ {
            print "  task-2 [006] d.... 2.650630: ipi_entry: (Function call interrupts)"
            print "  task-2 [006] d.... 2.650630: ipi_exit: (Function call interrupts)"
        }
    ' "$dir/wait" > "$dir/ipi"
    pm_mask=7
    awk '
        function pm(c,t,k,count) {
            printf "  swapper-0 [00%d] d.... 2.%s: rpm_%s: genpd:0:cpu%d flags-4 cnt-%d  dep-0  auto-1 p-0 irq-1 child-0\n",c,t,k,c,count
            printf "  swapper-0 [00%d] d.... 2.%s: rpm_return_int: rpm_%s+0xabc/0xdef:genpd:0:cpu%d ret=0\n",c,t,k,c
        }
        /uic_dispatch:/ {
            print "  swapper-0 [000] d.... 2.650601: cpu_idle: state=1 cpu_id=0"
            pm(0,"650604","suspend",0)
        }
        /uic_sent:/ {pm(0,"650622","resume",1)}
        /cpu_idle: .*cpu_id=6/ {pm(6,"650630","resume",1)}
        {print}
        /sched_switch: prev_comm/ {
            print "  swapper-0 [006] d.... 2.650623: cpu_idle: state=1 cpu_id=6"
            pm(6,"650623","suspend",0)
        }
    ' "$dir/ipi" > "$dir/pm"
    cp "$dir/pm" "$dir/rows"
    replay
    grep -q 'rpm lane=1 cpu=0 mask=7 invalid=0 pre=3 count=7 omitted=0 idle:1@-13 put:0@-10 putret:0@-10 get:1@8 getret:0@8 send:6@9 exit:0@10' "$dir/result"
    grep -q 'rpm lane=1 cpu=6 mask=7 invalid=0 pre=0 count=7 omitted=0 idle:1@9 put:0@9 putret:0@9 ipi:0@16 get:1@16 getret:0@16 exit:0@16' "$dir/result"
    if grep -Eq 'genpd|0xabc|swapper|private' "$dir/result"; then exit 1; fi
    if [ -n "${WAITER_OUTPUT:-}" ]; then cp "$dir/result" "$WAITER_OUTPUT.pm"; fi
    # Synthetic re-entry after the first exit. Reproduce the 14/15 edge
    # shapes and wrap the tail many times without moving the first pair.
    for extra in 7 8 200; do
        awk -v extra="$extra" '
            /rpm_.*cpu0/ && /650622/ { resume[++n]=$0; next }
            { print }
            /uic_sent:/ { for(i=1;i<=n;i++) { sub(/650622/,"650623",resume[i]); print resume[i] } }
            /cpu_idle: state=4294967295 cpu_id=0/ {
                for(i=0;i<extra;i++)
                    print "  swapper-0 [000] d.... 2.650624: cpu_idle: state=" (i%2 ? "4294967295" : "0") " cpu_id=0"
            }
        ' "$dir/pm" > "$dir/rows"
        replay
        grep -q "rpm lane=1 cpu=0 .*count=$((7+extra)) omitted=$((extra-5)) " "$dir/result"
        grep -q 'first lane=1 cpu=0 markers=1 start=0 count=7 open=0 idle:1@-13 put:0@-10 putret:0@-10 send:6@9 get:1@9 getret:0@9 exit:0@10' "$dir/result"
        grep -q 'first lane=1 cpu=6 markers=1 start=0 count=7 open=0 .*ipi:0@16 get:1@16 getret:0@16 exit:0@16' "$dir/result"
        if [ -n "${WAITER_OUTPUT:-}" ]; then cp "$dir/result" "$WAITER_OUTPUT.pm$extra"; fi
    done
    awk '/rpm_resume: genpd:0:cpu6/ {for(i=0;i<200;i++) print} {print}' "$dir/pm" > "$dir/rows"
    replay
    grep -q 'first lane=1 cpu=6 markers=1 start=0 count=207 open=0' "$dir/result"
    grep -q 'cpu=6 mask=7 invalid=0 pre=0 count=207 omitted=195 .*exit:0@16' "$dir/result"
    grep -q 'cpu=0 mask=7 invalid=0 pre=3 count=7 omitted=0' "$dir/result"
    sed 's/genpd:0:cpu6/genpd:0:cpu5/g' "$dir/pm" > "$dir/rows"
    replay
    grep -q 'cpu=6 mask=7 invalid=4' "$dir/result"
    pm_mask=0
    cp "$dir/ipi" "$dir/rows"
    replay
    grep -q 'ipi lane=1 mask=15 invalid=0 count=4 omitted=0 send:0@16/2 above:1@16/4 entry:1@16/5 exit:1@16/5' "$dir/result"
    if grep -q private "$dir/result"; then exit 1; fi
    if [ -n "${WAITER_OUTPUT:-}" ]; then cp "$dir/result" "$WAITER_OUTPUT.ipi"; fi
    sed 's/cpu=6 callsite/cpu=5 callsite/; s/Function call/Rescheduling/g' "$dir/ipi" > "$dir/rows"
    replay
    grep -q 'invalid=1 count=3 omitted=0 .*entry:2@16/5' "$dir/result"
    awk '/ipi_entry:/ {for(i=0;i<200;i++) print} {print}' "$dir/ipi" > "$dir/rows"
    replay
    grep -q 'invalid=0 count=204 omitted=192 send:0@16/2 .* exit:1@16/5' "$dir/result"
    grep -q 'count=7 omitted=0 out:0@9' "$dir/result"
    cp "$dir/wait" "$dir/rows"
    replay
    grep -q 'waiter lane=1 tid=1 send_cpu=6 result_cpu=6 moved=0 count=7 omitted=0 out:0@9 waking:6@16 wake:6@16 idle:4294967295@16 irq:22@16 end:22@16 in:6@16' "$dir/result"
    if grep -q private "$dir/result"; then exit 1; fi
    if [ -n "${WAITER_OUTPUT:-}" ]; then cp "$dir/result" "$WAITER_OUTPUT"; fi
    for edit in '/uic_signal:/d' '/uic_signalled:/d' '/uic_resumed:/d' '/uic_resumed:/s/task-1/task-3/' '/sched_waking/s/target_cpu/bad/'; do
        sed "$edit" "$dir/wait" > "$dir/rows"
        reject
    done
    sed '/sched_/d' "$dir/wait" > "$dir/rows"
    replay
    grep -q 'count=3 omitted=0 idle:' "$dir/result"
    awk '/irq_handler_entry: irq=22/ {for(i=0;i<200;i++) print} {print}' "$dir/wait" > "$dir/rows"
    replay
    grep -q 'count=207 omitted=195 out:0@9 .* in:6@16' "$dir/result"
    sed '/uic_resumed:/i\
  task-1 [006] d.... 2.650632: sched_migrate_task: comm=private pid=1 prio=120 orig_cpu=6 dest_cpu=5
    ' "$dir/wait" > "$dir/rows"
    replay
    grep -q 'moved=1 .*move:5@18' "$dir/result"
    pm_mask=7
    {
        sed 's/0x15600000/0x15800000/g' "$dir/pm"
        sed 's/ 2\./ 3./g' "$dir/pm"
        sed 's/0x15600000/0x15800000/g; s/ 2\./ 4./g' "$dir/pm"
        sed 's/ 2\./ 5./g' "$dir/pm"
    } > "$dir/rows"
    replay
    grep -q 'waiter lane=4 ' "$dir/result"
    if [ -n "${WAITER_OUTPUT:-}" ]; then cp "$dir/result" "$WAITER_OUTPUT.four"; fi
    pm_mask=0
    delivery_rows absent | sed '/uic_expired:/i\
  task-1 [003] d.... 3.164026: uic_resumed: (site) cmd=2 arg1=0x15600000 left=0
    ' > "$dir/rows"
    replay
    grep -q 'waiter lane=1 tid=1 send_cpu=3 result_cpu=3 moved=0 count=0 omitted=0' "$dir/result"
    if [ -n "${WAITER_OUTPUT:-}" ]; then cp "$dir/result" "$WAITER_OUTPUT.timeout"; fi
    ipi_mask=0
    replay
    grep -q 'ipi lane=1 mask=0 invalid=0 count=0 omitted=0' "$dir/result"
    grep -q ' uic_expired ' "$dir/result"
    grep -q ' uic_irq status=0x400 enable=0x470 cmd=0 arg1=0x0' "$dir/result"
    echo 'waiter replay passed'
)
echo 'dual lane replay and budget checks passed'
ufs_delivery=no
{ begin_lane; handler 2.650630 2.650640 present; finish_lane 2.650660 0; } > "$dir/rows"
sed '1s/ 0$/ 1/' "$dir/kprobe_profile" > "$dir/missed"
mv "$dir/missed" "$dir/kprobe_profile"
reject
echo 'UIC timing replay and loss checks passed'

# Use the validated mapping above, with a different simulated IRQ from D1.
[ "$ufs_shutdown_leaf" = 99 ]
. "$(dirname "$0")/stock-ufs-shutdown.sh"
ufs_trace_instance=$dir/late
ufs_trace_events=$ufs_trace_instance/events
ufs_uic_group=grizzly_end
ufs_uic_probes=
mkdir -p "$ufs_trace_instance/options"
echo '[mono]' > "$ufs_trace_instance/trace_clock"
for path in irq_gia/gia_irq_handler_entry irq_gia/gia_irq_handler_exit irq/irq_handler_entry power/cpu_idle; do
    mkdir -p "$ufs_trace_events/$path"
    touch "$ufs_trace_events/$path/format"
done
for name in $(awk '$1 == "stock_ufs_uic_add" && $2 !~ /^uic_(signal|signalled|resumed)$/ {print $2}' "$(dirname "$0")"/stock-ufs-*.sh); do
    mkdir -p "$ufs_trace_events/grizzly_end/$name"
done
: > "$dir/kprobe_events"
stock_ufs_shutdown_events
[ "$(grep -c '^p:grizzly_end/' "$dir/kprobe_events")" -eq 29 ]
for name in clk_request clk_transport clk_reply; do
    grep -Fxq 'lpcm == 8 && id == 0' "$ufs_trace_events/grizzly_end/$name/filter"
done
grep -Fq 'clk_cpm:goog_cpm_clk_send_mba_mail+0xec ' "$dir/kprobe_events"
grep -Fq 'cmd=-20(%x29):x32 arg1=-16(%x29):x32' "$dir/kprobe_events"
grep -qx 'cpu_id == 0' "$ufs_trace_events/power/cpu_idle/filter"
grep -Fxq 'CPU == 0 || (irq == 99 && name == "ufshcd")' "$ufs_trace_events/irq/irq_handler_entry/filter"
grep -q '0x81180000 .*0xd0850000' "$ufs_trace_events/grizzly_end/uic_expired/filter"
grep -qx 'pending & 0x400' "$ufs_trace_events/grizzly_end/uic_absent/filter"
stock_ufs_uic_trace_remove
[ "$(grep -c '^-:grizzly_end/' "$dir/kprobe_events")" -eq 29 ]
echo 'shutdown mapping, filters and cleanup passed'

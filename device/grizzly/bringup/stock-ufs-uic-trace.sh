# SPDX-License-Identifier: MIT
# shellcheck shell=sh

stock_ufs_uic_add() {
    ufs_group=${ufs_uic_group:-grizzly_uic}
    ufs_uic_event=$ufs_trace_events/$ufs_group/$1
    printf 'p:%s/%s %s\n' "$ufs_group" "$1" "$2" >> "$ufs_trace_mount/kprobe_events" || return 1
    ufs_uic_probes="$ufs_uic_probes $1"
    if [ "$#" -eq 3 ]; then
        printf '%s\n' "$3" > "$ufs_uic_event/filter" || return 1
    fi
    printf '1\n' > "$ufs_uic_event/enable"
}

# Use only the temporary instance. Let tracefs validate each filter
# against this kernel before the stock UFS module can load.
stock_ufs_delivery_event() {
    route_dir=$ufs_trace_events/$1
    [ -r "$route_dir/format" ] &&
        printf '%s\n' "$2" > "$route_dir/filter" &&
        printf '1\n' > "$route_dir/enable"
}

stock_ufs_delivery_freeze() {
    [ "$ufs_trace_state" = running ] &&
        printf '0\n' > "$ufs_trace_instance/tracing_on" &&
        IFS= read -r delivery_state < "$ufs_trace_instance/tracing_on" &&
        [ "$delivery_state" = 0 ]
}

stock_ufs_delivery_enable() {
    route_node='dev_name ~ "*3c272040*"'
    for route_event in gia_irq_handler_entry gia_irq_handler_exit; do
        stock_ufs_delivery_event "irq_gia/$route_event" "$route_node" || return 1
    done
    # Mapping may predate arming. Unmask also carries the child mapping.
    for route_event in gia_domain_map gia_irq_unmask; do
        stock_ufs_delivery_event "irq_gia/$route_event" "$route_node && hwirq == 26" || return 1
    done
    if [ "${ufs_mode:-}" = irq-timing-v5 ]; then
        stock_ufs_delivery_event sched/sched_switch 'CPU == 6' &&
            stock_ufs_delivery_event sched/sched_migrate_task 'orig_cpu == 6 || dest_cpu == 6' &&
            stock_ufs_delivery_event sched/sched_waking 'target_cpu == 6 || CPU == 0' &&
            stock_ufs_delivery_event sched/sched_wakeup 'target_cpu == 6 || CPU == 0' &&
            stock_ufs_delivery_event irq/irq_handler_exit 'CPU == 6' &&
            stock_ufs_delivery_event irq/irq_handler_entry 'CPU == 0 || CPU == 6 || name == "ufshcd"' &&
            stock_ufs_delivery_event power/cpu_idle 'cpu_id == 0 || cpu_id == 6' || return 1
        # Optional tracepoints. The send filter uses the destination field,
        # whereas entry/exit use the executing CPU. Preserve UIC on partial support.
        ipi_mask=0
        if stock_ufs_delivery_event ipi/ipi_send_cpu 'cpu == 6'; then ipi_mask=1; fi
        if stock_ufs_delivery_event ipi/ipi_entry 'CPU == 6'; then ipi_mask=$((ipi_mask+2)); fi
        if stock_ufs_delivery_event ipi/ipi_exit 'CPU == 6'; then ipi_mask=$((ipi_mask+4)); fi
        if stock_ufs_delivery_event power/cpu_idle_miss 'cpu_id == 6'; then ipi_mask=$((ipi_mask+8)); fi
        # Only idle tasks on their own virtual PSCI device. No UIC register reads.
        pm_filter='common_pid == 0 && ((CPU == 0 && name == "genpd:0:cpu0") || (CPU == 6 && name == "genpd:0:cpu6"))'
        pm_mask=0
        if stock_ufs_delivery_event rpm/rpm_suspend "$pm_filter && flags == 4"; then pm_mask=1; fi
        if stock_ufs_delivery_event rpm/rpm_resume "$pm_filter && flags == 4"; then pm_mask=$((pm_mask+2)); fi
        if stock_ufs_delivery_event rpm/rpm_return_int "$pm_filter"; then pm_mask=$((pm_mask+4)); fi
        stock_inventory_log "UFS delivery armed HSIO input=26 CPU0 and CPU6 waiter ipi_mask=$ipi_mask rpm_mask=$pm_mask"
        return $?
    fi
    stock_ufs_delivery_event irq/irq_handler_entry 'CPU == 0 || name == "ufshcd"' &&
        stock_ufs_delivery_event power/cpu_idle 'cpu_id == 0' || return 1
    stock_inventory_log 'UFS delivery armed HSIO input=26 CPU0 IRQ and idle'
}

# Exact D1 only. Sample existing CPU registers, never the MMIO window.
# Entry is just after PACIASP. Exit is after w0 receives the return code.
stock_ufs_uic_timing_enable() {
    IFS= read -r timing_clock < "$ufs_trace_instance/trace_clock" || return 1
    case $timing_clock in *'[mono]'*) ;; *) return 1 ;; esac
    printf '0\n' > "$ufs_trace_instance/options/overwrite" || return 1
    if [ "${ufs_delivery:-no}" = yes ]; then
        stock_ufs_delivery_enable || return 1
    fi
    stock_ufs_uic_add uic_enter 'ufshcd_intr+0x4 irq=%x0:u32' &&
    stock_ufs_uic_add uic_before_is 'ufshcd_intr+0x3c budget=%x25:u32' &&
    stock_ufs_uic_add uic_first_is 'ufshcd_intr+0x44 status=%x0:x32' &&
    stock_ufs_uic_add uic_before_ack 'ufshcd_intr+0xec status=%x20:x32 pending=%x22:x32' &&
    stock_ufs_uic_add uic_after_ack 'ufshcd_intr+0xf8 pending=%x22:x32' &&
    stock_ufs_uic_add uic_lock 'ufshcd_intr+0x104 pending=%x22:x32' &&
    stock_ufs_uic_add uic_locked 'ufshcd_intr+0x110 pending=%x22:x32' &&
    # The fallthrough from CBZ proves presence. Its target is also used
    # for other causes, so only classify absence with bit 10 set.
    stock_ufs_uic_add uic_present 'ufshcd_intr+0x118 pending=%x22:x32' &&
    stock_ufs_uic_add uic_absent 'ufshcd_intr+0x1c8 pending=%x22:x32' 'pending & 0x400' &&
    stock_ufs_uic_add uic_exit 'ufshcd_intr+0xac8 handled=%x0:u32' || return 1

    timing_lane='cmd=+0(%x19):u32 arg1=+4(%x19):x32 ret=%x21:s32'
    # The timeout branch precedes printk and the active flag recheck.
    stock_ufs_uic_add uic_expired 'ufshcd_wait_for_uic_cmd+0x80 cmd=+0(%x19):u32 arg1=+4(%x19):x32' "$lane_filter" &&
    stock_ufs_uic_add uic_wait_lock "ufshcd_wait_for_uic_cmd+0x40 $timing_lane" "$lane_filter" &&
    stock_ufs_uic_add uic_clear "ufshcd_wait_for_uic_cmd+0x50 $timing_lane" "$lane_filter" &&
    stock_ufs_uic_add uic_cleared "ufshcd_wait_for_uic_cmd+0x54 $timing_lane" "$lane_filter"
}

# Combined capture frees the larger startup ring before shutdown.
stock_ufs_dual_lane() {
    [ "${ufs_delivery:-no}" = yes ] &&
        { [ "${ufs_shutdown:-no}" = no ] || [ "${ufs_combined:-no}" = yes ]; }
}

# Keep the startup report small enough to coexist with the shutdown tail.
# Only the last batch includes the profile. A partial stream has no end.
stock_ufs_start_row() {
    case $1 in ''|*'|'*) return 1 ;; esac
    [ "${#1}" -lt 870 ] || return 1
    if [ $((${#start_batch} + ${#1} + 1)) -gt 870 ]; then
        stock_inventory_log "UFS86 $start_seq data $start_count $start_batch" || return 1
        start_seq=$((start_seq + 1))
        start_batch=
    fi
    start_batch="$start_batch$1|"
    start_count=$((start_count + 1))
}

stock_ufs_uic_trace_enable() {
    [ "$("$ufs_trace_bb" uname -r)" = 6.12.81-android16-6-gf5369e7496cb-ab16467452-4k ] &&
        [ -f "$ufs_trace_mount/kprobe_events" ] &&
        [ ! -d "$ufs_trace_mount/events/grizzly_uic" ] || return 1
    "$ufs_trace_bb" awk '$1 == "ufs" { found=1 } END { exit found }' /proc/modules || return 1

    if [ "${ufs_nop:-no}" = yes ]; then
        stock_ufs_nop_enable
        return $?
    fi
    read_filter='cmd == 1 && (arg1 == 0x15870000 || arg1 == 0x15860000)'
    power_filter='cmd == 2 && arg1 == 0x15710000'
    # Lane setup is the intermittent pre-inventory timeout. Keep its DME SET
    # in the same bounded register/RAM-only trace as the capability reads.
    lane_filter='cmd == 2 && arg1 == 0x15600000'
    if stock_ufs_dual_lane; then
        lane_filter='cmd == 2 && (arg1 == 0x15800000 || arg1 == 0x15600000)'
    fi
    wait_filter="($read_filter) || ($lane_filter)"
    command_filter="($wait_filter) || ($power_filter)"
    command='cmd=+0(%x19):u32 arg1=+4(%x19):x32 arg2=+8(%x19):x32 arg3=+12(%x19):x32'
    # Both stock dispatch branches go through these two points. The first
    # is after the command becomes active, before the argument writes.
    stock_ufs_uic_add uic_dispatch "__ufshcd_send_uic_cmd+0x88 $command" "$command_filter" &&
    stock_ufs_uic_add uic_sent "__ufshcd_send_uic_cmd+0x10c $command" "$command_filter" &&
    stock_ufs_uic_add uic_read_result "ufshcd_wait_for_uic_cmd+0x68 $command ret=%x21:s32" "$wait_filter" ||
        return 1
    # This wrapper only issues PA_PWRMODE. x0 holds the just-returned status.
    stock_ufs_uic_add uic_power_result 'ufshcd_uic_change_pwr_mode+0x90 ret=%x0:s32' ||
        return 1

    # IRQ has already read IS and IE. The command pointer comes from HBA
    # RAM and can be null after the waiter clears it on timeout.
    command='cmd=+0(+432(%x19)):u32 arg1=+4(+432(%x19)):x32'
    irq_filter="(status & 0x470) && (($command_filter) || cmd == 0)"
    if [ "${ufs_irq_timing:-no}" = yes ]; then
        stock_ufs_uic_timing_enable || return 1
        irq_filter='status & 0x470'
    fi
    stock_ufs_uic_add uic_irq "ufshcd_intr+0xe0 status=%x20:x32 enable=%x0:x32 $command" \
        "$irq_filter" || return 1
    command='cmd=+0(%x27):u32 arg1=+4(%x27):x32'
    # D1: bracket complete(cmd + 0x18). Filter the other branch to
    # +0x19c and sample the wait return before the timeout test.
    if [ "${ufs_mode:-}" = irq-timing-v5 ]; then
        stock_ufs_uic_add uic_signal "ufshcd_intr+0x194 $command" "$lane_filter" &&
        stock_ufs_uic_add uic_signalled "ufshcd_intr+0x19c $command pending=%x22:x32" "($lane_filter) && (pending & 0x400)" &&
        stock_ufs_uic_add uic_resumed 'ufshcd_wait_for_uic_cmd+0x38 cmd=+0(%x19):u32 arg1=+4(%x19):x32 left=%x0:u64' "$lane_filter" ||
            return 1
    fi
    # At +0x184 stock has copied the ARG2 result into RAM and has just read ARG3.
    stock_ufs_uic_add uic_reply "ufshcd_intr+0x184 $command arg2=+8(%x27):x32 arg3=%x0:x32" "$command_filter" &&
    stock_ufs_uic_add uic_power_irq "ufshcd_intr+0x1ac $command pending=%x22:x32" "$power_filter"
}

stock_ufs_uic_trace_remove() {
    ufs_uic_cleanup=0
    for ufs_uic_name in $ufs_uic_probes; do
        printf '0\n' > "$ufs_trace_events/${ufs_uic_group:-grizzly_uic}/$ufs_uic_name/enable" || ufs_uic_cleanup=1
        printf '%s\n' "-:${ufs_uic_group:-grizzly_uic}/$ufs_uic_name" >> "$ufs_trace_mount/kprobe_events" ||
            ufs_uic_cleanup=1
    done
    return "$ufs_uic_cleanup"
}

# A scan can produce many unrelated interrupts. Keep 8 rows before
# each lane dispatch, its entire wait and 8 after (16 each in legacy modes).
# On timeout
# continue through the late completion and handler exit even across noise.
stock_ufs_uic_timing_dump() {
    delivery=0
    if [ "${ufs_delivery:-no}" = yes ]; then delivery=1; fi
    dual=0
    if stock_ufs_dual_lane; then dual=1; fi
    ipi_mask=${ipi_mask:-0}
    waiter=0
    if [ "${ufs_mode:-}" = irq-timing-v5 ]; then waiter=1; fi
    timing_output=$("$ufs_trace_bb" awk -v pm_mask="${pm_mask:-0}" -v armed="$ipi_mask" -v waiter="$waiter" -v dual="$dual" -v delivery="$delivery" -v names="$ufs_uic_probes" '
        BEGIN {
            context=(dual ? 8 : 16)
            limit=(delivery ? 192 : 128)
            n=split(names, list, " ")
            for (i=1; i<=n; i++) allowed[list[i]]=1
        }
        # Dual-lane delivery uses the phase summaries. A shared
        # parent is provisional until the mapped action and UFS entry.
        # Keep trace order even for equal timestamps. Each phase has
        # its own tail so an IRQ burst cannot evict pre-expiry evidence.
        # Last-of-kind records survive eviction and include their index.
        function edges(    i,skip) {
            if (phase!="" && lanes<=4 && !bad) {
                skip=(edge_count>8 ? edge_count-8 : 0)
                printf "edges lane=%d attr=%s occurrence=%d part=%s expired=%d",lanes,attr,occurrence,phase,expired
                printf " exit=%s enter=%s irq=%s omitted=%d",last_exit,last_enter,last_irq,skip
                for (i=skip; i<edge_count; i++) printf " %s",tail[i%8]
                printf "\n"
            }
            edge_count=0
            last_exit=last_enter=last_irq="unknown"
        }
        # Charge the previous trace state before changing it. An idle
        # request is not proof of hardware residency. IRQ rows alone
        # cannot establish state, even at the same timestamp as an exit.
        function account(now,    span) {
            span=now-accounted_to
            if (span<0) bad++
            else if (!idle_known) unknown_us+=span
            else if (idle=="awake") outside_us+=span
            else requested_us+=span
            accounted_to=now
            if (requested_us+outside_us+unknown_us!=now-phase_start) bad++
        }
        function boundary(next_phase, now,    delta) {
            if (phase!="") {
                account(now)
                delta=now-phase_start
                if (delta<phase_last) bad++
                if (delta-phase_last>quiet) quiet=delta-phase_last
                if (lanes<=4 && !bad) {
                    printf "phase lane=%d attr=%s occurrence=%d part=%s idle_start=%s", lanes,attr,occurrence,phase,initial
                    printf " duration_us=%d irq=%d enter=%d exit=%d",delta,others,enters,exits
                    printf " first_us=%d last_us=%d gap_us=%d",phase_first,(phase_first<0 ? -1 : phase_last),quiet
                    printf " requested_us=%d outside_us=%d unknown_us=%d%s\n",requested_us,outside_us,unknown_us,split_at
                }
            }
            edges()
            phase=next_phase
            phase_start=accounted_to=now
            requested_us=outside_us=unknown_us=0
            split_at=""
            initial=(idle_known ? idle : "unknown")
            phase_first=-1
            phase_last=quiet=others=enters=exits=0
        }
        function activity(kind, ts,    delta,stamp) {
            if (dual && phase!="") {
                delta=now_us-phase_start
                if (delta<phase_last) bad++
                if (delta-phase_last>quiet) quiet=delta-phase_last
                if (phase_first<0) phase_first=delta
                phase_last=delta
                stamp=(edge_count+1) "@" ts
                if (kind=="other_irq") {
                    others++
                    last_irq=stamp ":" substr(body,5,index(body," ")-5)
                    tail[edge_count%8]="irq:" last_irq
                } else if (idle=="awake") {
                    exits++
                    last_exit=stamp
                    tail[edge_count%8]="exit:" last_exit
                } else {
                    enters++
                    last_enter=stamp ":" idle
                    tail[edge_count%8]="enter:" last_enter
                }
                edge_count++
            }
            if (!(active || late)) return
            if (!hits[kind]++) first[kind]=ts
            last_ts[kind]=ts
            if (expired) after[kind]++
            if (kind=="other_irq") {
                if (ts-prev_irq>gap) { gap=ts-prev_irq; gap_start=prev_irq }
                prev_irq=ts
            }
            if (kind=="idle") idle_state=body
        }
        function report(ts,    i,k) {
            if (!delivery || !window || lanes>4) return
            if (dual) {
                if (phase!="post_parent" || !matched[lanes] || ts=="") bad++
                boundary("",now_us)
            }
            for (i=1; i<=2; i++) {
                k=(i==1 ? "idle" : "other_irq")
                printf "cpu0 lane=%d kind=%s count=%d first=%s last=%s", lanes,k,hits[k],first[k],last_ts[k]
                printf " after_expiry=%d",after[k]
                if (i==2 && ts!="") {
                    if (ts-prev_irq>gap) { gap=ts-prev_irq; gap_start=prev_irq }
                    printf " gap_start=%s gap_us=%.0f", gap_start, gap*1000000
                }
                after[k]=0
                if (i==1 && hits[k]) printf " %s", idle_state
                if (dual) printf " attr=%s occurrence=%d",attr,occurrence
                print ""
                hits[k]=0
                first[k]=last_ts[k]=""
            }
            window=0
        }
        # Only the sender TID and numeric CPU/IRQ data leave the ring.
        # Keep the first four and last eight edges, not an unbounded log.
        function edge(kind,value,    rec) {
            rec=kind ":" value "@" (now_us-origin)
            if (nw<4) head[nw]=rec
            else ring[nw%8]=rec
            nw++
        }
        # Preserve merge order at microsecond ties with the number of
        # preceding waiter edges. Keep symbols and task names out of pstore.
        # Keep the open idle request across dispatch. Each CPU gets its
        # own first four and last eight edges, including any prehistory.
        # Pin the open request at the first in-window send, independently
        # of the rolling context. Never carry a marker into another lane.
        function pm_first(c,kind,value,    i,n,key) {
            if (kind=="send" || kind=="ipi") {
                if (++markers[c]>1) return
                n=pm_open[c] ? prior_n[c] : 0
                first_at[c]=pm_n[c]-n
                for (i=0;i<n && n<8;i++) {
                    key=c ":" (i<4 ? i : 4+i%8)
                    saved[c ":" i]=prior_v[key] "@" (prior_t[key]-origin)
                }
                saved_n[c]=n
                saving[c]=1
            }
            if (!saving[c]) return
            n=saved_n[c]++
            if (n<8) saved[c ":" n]=kind ":" value "@" (now_us-origin)
            if (kind=="exit" || !pm_open[c]) saving[c]=0
        }
        function pm_keep(c,kind,value,    n,key) {
            if (!active && !pm_open[c]) return
            if (active) pm_first(c,kind,value)
            if (pm_open[c] && kind!="send" && kind!="ipi") {
                n=prior_n[c]++
                key=c ":" (n<4 ? n : 4+n%8)
                prior_t[key]=now_us
                prior_v[key]=kind ":" value
            }
            if (active) {
                n=pm_n[c]++
                key=c ":" (n<4 ? n : 4+n%8)
                pm_v[key]=kind ":" value "@" (now_us-origin)
            }
        }
        function pm_begin(c,    i,n,key) {
            n=pm_open[c] ? prior_n[c] : 0
            markers[c]=saving[c]=saved_n[c]=first_at[c]=0
            pm_pre[c]=pm_n[c]=n
            for (i=0;i<n;i++) {
                if (i==4 && n>12) i=n-8
                key=c ":" (i<4 ? i : 4+i%8)
                pm_v[key]=prior_v[key] "@" (prior_t[key]-origin)
            }
        }
        function pm_report(c,    i,n,skip) {
            n=pm_n[c]
            skip=n>12 ? n-12 : 0
            printf "rpm lane=%d cpu=%d mask=%d invalid=%d pre=%d count=%d omitted=%d",lanes,c,pm_mask,pm_bad,pm_pre[c],n,skip
            for (i=0;i<n;i++) {
                if (i==4 && skip) i+=skip
                printf " %s",pm_v[c ":" (i<4 ? i : 4+i%8)]
            }
            printf "\n"
        }
        function pm_first_report(c,    i,n) {
            n=saved_n[c]
            printf "first lane=%d cpu=%d markers=%d start=%d count=%d open=%d",lanes,c,markers[c],first_at[c],n,saving[c]
            for (i=0;i<n && n<=8;i++) printf " %s",saved[c ":" i]
            printf "\n"
        }
        function pm_event(c,    state,kind,value) {
            if (name=="cpu_idle" && (c==0 || c==6)) {
                if (body !~ ("^state=[0-9]+ cpu_id=" c "$")) return 0
                state=substr(body,7,index(body," ")-7)
                if (state=="4294967295") {
                    pm_keep(c,"exit",0)
                    pm_open[c]=0
                } else {
                    pm_open[c]=1
                    prior_n[c]=0
                    pm_keep(c,"idle",state)
                }
                return 0
            }
            if (name !~ /^rpm_/) return 0
            if (c!=0 && c!=6) { pm_bad++; return 1 }
            if (name=="rpm_return_int") {
                if (body !~ (":genpd:0:cpu" c " ret=-?[0-9]+$")) { pm_bad++; return 1 }
                if (body ~ /^rpm_idle[+:]/) return 1
                if (body ~ /^rpm_suspend[+:]/) kind="putret"
                else if (body ~ /^rpm_resume[+:]/) kind="getret"
                else { pm_bad++; return 1 }
                sub(/^.* ret=/,"",body)
                value=body+0
            } else if (name ~ /^rpm_(suspend|resume)$/ &&
                       body ~ ("^genpd:0:cpu" c " flags-4 cnt--?[0-9]+ +dep--?[0-9]+ +auto-[01] +p-[01] +irq-1 +child-[0-9]+$")) {
                kind=(name=="rpm_suspend" ? "put" : "get")
                sub(/^.* cnt-/,"",body)
                value=body+0
            } else { pm_bad++; return 1 }
            pm_keep(c,kind,value)
            return 1
        }
        function ipi_event(    kind,value,a,rec) {
            if (!active) return
            if (name=="ipi_send_cpu" && body ~ /^cpu=6 callsite=.+ callback=.+$/) {
                kind="send"
                value=cpu+0
                pm_keep(6,"ipi",value)
            } else if (cpu+0==6 && name=="cpu_idle_miss" &&
                       body ~ /^cpu_id=6 state=[0-9]+ type=(above|below)$/) {
                split(body,a," ")
                kind=substr(a[3],6)
                value=substr(a[2],7)
            } else if (cpu+0==6 && name ~ /^ipi_(entry|exit)$/ && body ~ /^\(.+\)$/) {
                kind=substr(name,5)
                value=(body=="(Function call interrupts)" ? 1 : (body=="(Rescheduling interrupts)" ? 2 : 0))
            } else { invalid_ipi++; return }
            rec=kind ":" value "@" (now_us-origin) "/" nw
            if (ni<4) ifirst[ni]=rec
            else ilast[ni%8]=rec
            ni++
        }
        function ipi_report(    i,skip) {
            skip=(ni>12 ? ni-12 : 0)
            printf "ipi lane=%d mask=%d invalid=%d count=%d omitted=%d",lanes,armed,invalid_ipi,ni,skip
            for (i=0;i<ni && i<4;i++) printf " %s",ifirst[i]
            for (i=4+skip;i<ni;i++) printf " %s",ilast[i%8]
            printf "\n"
        }
        function waiter_event(    a,b,p,q,state) {
            if (name ~ /^(ipi_send_cpu|ipi_entry|ipi_exit|cpu_idle_miss)$/) {
                ipi_event()
                return 1
            }
            if (name=="irq_handler_exit" || (name=="irq_handler_entry" && cpu+0==6 && body !~ / name=ufshcd$/)) {
                if (cpu+0!=6 || body !~ /^irq=[0-9]+ (name|ret)=/) bad++
                else if (active) edge(name=="irq_handler_exit" ? "end" : "irq",substr(body,5,index(body," ")-5))
                return 1
            }
            if (name=="cpu_idle" && cpu+0==6) {
                if (body !~ /^state=[0-9]+ cpu_id=6$/) bad++
                else if (active) edge("idle",substr(body,7,index(body," ")-7))
                return 1
            }
            if (name !~ /^sched_/) return 0
            if (!active) return 1
            if (name=="sched_switch") {
                if (cpu+0!=6 || split(body,a," ==> ")!=2) { bad++; return 1 }
                if (a[1] ~ / prev_pid=[0-9]+ prev_prio=[0-9]+ prev_state=[A-Za-z+|]+$/ &&
                    a[2] ~ / next_pid=[0-9]+ next_prio=[0-9]+$/) {
                    sub(/^.* prev_pid=/,"",a[1]); sub(/^.* next_pid=/,"",a[2])
                    state=a[1]; sub(/^.* prev_state=/,"",state)
                } else if (a[1] ~ /:[0-9]+ \[[0-9]+\] [A-Za-z+|]+$/ && a[2] ~ /:[0-9]+ \[[0-9]+\]$/) {
                    sub(/^.*:/,"",a[1]); sub(/^.*:/,"",a[2])
                    state=a[1]; sub(/^.* /,"",state)
                } else { bad++; return 1 }
                if (a[1]+0==tid) edge("out",state ~ /^R/ ? 1 : 0)
                if (a[2]+0==tid) edge("in",6)
                return 1
            }
            if (body !~ / pid=[0-9]+ prio=[0-9]+ /) { bad++; return 1 }
            sub(/^.* pid=/,"",body)
            if (body+0!=tid) return 1
            if (name=="sched_migrate_task" && body ~ / orig_cpu=[0-9]+ dest_cpu=[0-9]+$/) {
                sub(/^.* dest_cpu=/,"",body)
                edge("move",body+0)
                moved=1
            } else if ((name=="sched_waking" || name=="sched_wakeup") && body ~ / target_cpu=[0-9]+$/) {
                sub(/^.* target_cpu=/,"",body)
                edge(name=="sched_waking" ? "waking" : "wake",body+0)
                if (body+0!=6) moved=1
            } else bad++
            return 1
        }
        function waiter_report(    i,skip) {
            skip=(nw>12 ? nw-12 : 0)
            printf "waiter lane=%d tid=%d send_cpu=%d result_cpu=%d moved=%d count=%d omitted=%d",lanes,tid,sender,cpu,moved,nw,skip
            for (i=0;i<nw && i<4;i++) printf " %s",head[i]
            for (i=4+skip;i<nw;i++) printf " %s",ring[i%8]
            printf "\n"
        }
        function route(    f,n,irq,hw) {
            if (name=="cpu_idle") {
                if (cpu+0 || body !~ /^state=[0-9]+ cpu_id=0$/) bad++
                else {
                    if (dual && phase!="") account(now_us)
                    idle=(body ~ /^state=4294967295 / ? "awake" : substr(body,7,index(body," ")-7))
                    if (dual) {
                        if (idle_known && now_us<idle_at) bad++
                        idle_known=1
                        idle_at=now_us
                        if (idle!="awake") {
                            if (idle+0>255) bad++
                            entry_known=1
                            entry_at=now_us
                        }
                    }
                    activity("idle",event[1])
                }
                return 0
            }
            if (name=="irq_handler_entry") {
                if (body !~ /^irq=[0-9]+ name=.+$/) { bad++; return 0 }
                if (body !~ / name=ufshcd$/) {
                    if (cpu+0) bad++
                    else activity("other_irq",event[1])
                    return 0
                }
                sub(/ name=.*/, "", body)
                action[cpu]=substr(body,5)
                return 1
            }
            if (body !~ /^dev_name=[^, ]*3c272040[^, ]*, (virq=[0-9]+, hwirq=[0-9]+|hwirq=[0-9]+, virq=[0-9]+)$/) {
                bad++
                return 0
            }
            split(body,f,", ")
            for (n=2; n<=3; n++) {
                if (f[n] ~ /^virq=/) irq=substr(f[n],6)
                else hw=substr(f[n],7)
            }
            body="hwirq=" hw " virq=" irq
            if (name=="gia_domain_map" || name=="gia_irq_unmask") {
                if (hw!=26 || !irq || (leaf && leaf!=irq)) bad++
                leaf=irq
                return 1
            }
            if (name=="gia_irq_handler_entry") {
                if (hw!=410 || parent[cpu]) bad++
                if (dual && phase!="") {
                    if (phase=="post_parent" || !irq) bad++
                    candidate=cpu
                    boundary("post_parent",now_us)
                }
                parent[cpu]=irq
                action[cpu]=0
            } else if (name=="gia_irq_handler_exit") {
                if (dual && phase=="post_parent" && cpu==candidate && !paired[cpu]) bad++
                if (paired[cpu]) {
                    if (hw!=410 || parent[cpu]!=irq || !returned[cpu]) bad++
                    else closed++
                    closing=1
                }
                parent[cpu]=paired[cpu]=0
            } else bad++
            return 1
        }
        function emit(i, text) {
            if (i <= last) return
            last=i
            if (++selected <= limit) print text
        }
        /entries-in-buffer\/entries-written:/ && match($0, /[0-9]+\/[0-9]+/) {
            split(substr($0, RSTART, RLENGTH), counts, "/")
        }
        /^#/ { next }
        /LOST EVENTS/ { lost++; next }
        {
            if (!match($0, /\[[0-9]+\]/)) { bad++; next }
            prefix=substr($0,1,RSTART-1)
            cpu=substr($0, RSTART+1, RLENGTH-2)
            if (!match($0, /[0-9]+\.[0-9]+: [a-z_]+: /)) { bad++; next }
            split(substr($0, RSTART, RLENGTH), event, ": ")
            body=substr($0, RSTART+RLENGTH)
            name=event[2]
            if (dual) {
                now_us=int(event[1]*1000000+0.5)
                if (phase!="" && now_us<previous_us) bad++
                previous_us=now_us
            }
            closing=0
            parsed++
            if (name in allowed) {
                if (!sub(/^\([^)]*\) /, "", body) ||
                    body !~ /^([a-z][a-z0-9]*=(0x[0-9a-fA-F]+|-?[0-9]+) ?)+$/) {
                    bad++
                    next
                }
            } else {
                if (!delivery) { bad++; next }
                if (waiter && pm_event(cpu+0)) next
                if (waiter && waiter_event()) next
                if (!route()) next
            }
            row=event[1] " cpu=" cpu " " name " " body
            # Snapshot before history buffering. Never add pre-send time
            # to the phase totals. Equal timestamps follow trace order.
            if (dual && name=="uic_sent") {
                if (idle_known && now_us<idle_at) bad++
                row=row sprintf(" idle_state=%d state_age_us=%d entry_age_us=%d",
                    !idle_known ? -2 : (idle=="awake" ? -1 : idle+0),
                    idle_known ? now_us-idle_at : -1,
                    entry_known ? now_us-entry_at : -1)
            }
            total++
            selector=""
            if (body ~ /(^| )arg1=0x15600000( |$)/) selector="0x1560"
            if (dual && body ~ /(^| )arg1=0x15800000( |$)/) selector="0x1580"
            lane=(selector!="")
            if (dual && lane && body !~ /(^| )cmd=2( |$)/) bad++
            if (lane && name=="uic_dispatch") {
                if (active || (delivery && late)) bad++
                if (waiter) {
                    ni=invalid_ipi=nw=moved=signal=signalled=resumed=locked=0
                    origin=now_us
                    pm_begin(0)
                    pm_begin(6)
                    if (!match(prefix,/-[0-9]+[[:space:]]+$/)) bad++
                    tid=substr(prefix,RSTART+1)+0
                    sender=cpu+0
                    if (!tid) bad++
                }
                attr=selector
                occurrence=++seen_attr[attr]
                sent=reply=status_seen=0
                window=1
                expired=gap=0
                prev_irq=gap_start=event[1]
                active=1
                lanes++
                for (i=total-context; i<total; i++)
                    if (i>0) emit(i, history[i%context])
            }
            # A cleared slot can report cmd=0 after timeout. Keep that
            # IRQ in the open window without inventing a selector for it.
            if (dual && lane && name!="uic_dispatch") {
                if (!active || selector!=attr) bad++
                if (waiter) {
                    if (name ~ /^uic_(sent|resumed|wait_lock|read_result)$/) {
                        if (!match(prefix,/-[0-9]+[[:space:]]+$/) || substr(prefix,RSTART+1)+0!=tid) bad++
                        if (cpu+0!=sender) moved=1
                        if (name=="uic_sent") {
                            sender=cpu+0
                            pm_keep(0,"send",sender)
                        }
                    }
                    if (name=="uic_signal" && (!reply || ++signal!=1 || !paired[cpu])) bad++
                    if (name=="uic_signalled" && (!signal || ++signalled!=1 || !paired[cpu])) bad++
                    if (name=="uic_resumed" && (!sent || ++resumed!=1 || body !~ / left=[0-9]+$/)) bad++
                    if (name=="uic_wait_lock" && (!resumed || ++locked!=1)) bad++
                    if (name=="uic_read_result") {
                        if (!locked || reply!=signalled || signal!=signalled) bad++
                        waiter_report()
                        ipi_report()
                        pm_report(0)
                        pm_report(6)
                        pm_first_report(0)
                        pm_first_report(6)
                    }
                }
                if (name=="uic_sent") {
                    if (++sent!=1 || phase!="") bad++
                    boundary("pre_parent",now_us)
                }
                if (name=="uic_expired") {
                    if (!sent || expired) bad++
                    if (phase=="pre_parent") boundary("expired_wait",now_us)
                    # The handler may already be running. Preserve both
                    # sides without restarting the post-parent counters.
                    else if (phase=="post_parent") {
                        account(now_us)
                        split_at=sprintf(" expiry_us=%d before_us=%d,%d,%d",now_us-phase_start,requested_us,outside_us,unknown_us)
                        edges()
                    }
                }
                if (name=="uic_irq" && paired[cpu]) status_seen=1
                if (name=="uic_reply" && (!status_seen || ++reply!=1)) bad++
                if (name=="uic_read_result") {
                    if (sent!=1 || body !~ / ret=-?[0-9]+$/) bad++
                    if (body ~ / ret=0$/ && reply!=1) bad++
                    if (body ~ / ret=-110$/ && !expired) bad++
                }
            }
            if (lane && name=="uic_expired") expired=1
            if (delivery && name=="uic_enter" && (active || late)) {
                if (!parent[cpu] || !leaf || action[cpu]!=leaf || body!="irq=" leaf) bad++
                else {
                    if (dual && (phase!="post_parent" || cpu!=candidate || matched[lanes])) bad++
                    paired[cpu]=1
                    returned[cpu]=0
                    pairs++
                    matched[lanes]=1
                }
                action[cpu]=0
            }
            if (delivery && name=="uic_exit" && paired[cpu]) returned[cpu]=1
            history[total%context]=row
            if (active || total<=through || late || (dual && (pairs!=closed || closing)))
                emit(total, row)
            if (lane && name=="uic_read_result") {
                if (!active) bad++
                active=0
                through=total+context
                late=(body ~ /ret=-110( |$)/)
                if (!late) report(event[1])
            }
            if (late && name=="uic_absent" && (!dual || paired[cpu])) late_cpu=cpu
            if (late && name=="uic_exit" && cpu==late_cpu) {
                late=0
                late_cpu=""
                report(event[1])
            }
        }
        END {
            report()
            if (delivery) {
                for (i=1; i<=lanes; i++) if (!matched[i]) bad++
                if (lanes>4 || late || !leaf || !pairs || pairs!=closed) bad++
                printf "delivery leaf=%d paired=%d closed=%d\n",leaf,pairs,closed
            }
            ok=(counts[1]!="" && counts[1]==counts[2] && parsed==counts[1] &&
                lanes>0 && !active && !lost && !bad && selected<=limit)
            printf "timing entries=%s/%s parsed=%d selected=%d malformed=%d lost=%d lanes=%d complete=%d\n",
                counts[1], counts[2], parsed, selected, bad, lost, lanes, ok
        }
    ' "$ufs_trace_instance/trace") || return 1
    start_seq=1 start_count=0 start_batch=
    if [ "${ufs_combined:-no}" = yes ]; then ufs_shutdown_leaf=; fi
    while IFS= read -r timing_line; do
        if [ "${ufs_combined:-no}" = yes ]; then
            stock_ufs_start_row "$timing_line" || return 1
        else
            stock_inventory_log "UFS UIC $timing_line" || return 1
        fi
        case $timing_line in
            "delivery leaf="*)
                mapped_leaf=${timing_line#delivery leaf=}
                ufs_shutdown_leaf=${mapped_leaf%% *} ;;
        esac
        timing_summary=$timing_line
    done <<EOF_TIMING
$timing_output
EOF_TIMING
    timing_profile=$("$ufs_trace_bb" awk -v names="$ufs_uic_probes" '
        BEGIN {
            n=split(names, list, " ")
            for (i=1; i<=n; i++) wanted[list[i]]=1
        }
        ($1 in wanted) && $3 ~ /^[0-9]+$/ {
            delete wanted[$1]
            found++
            missed+=$3
        }
        END { printf "profile probes=%d missed=%d", found, missed }
    ' "$ufs_trace_mount/kprobe_profile") || return 1
    if [ "${ufs_combined:-no}" = yes ]; then
        stock_ufs_start_row "timing $timing_profile" || return 1
        stock_inventory_log "UFS86 $start_seq end $start_count $start_batch" || return 1
    else
        stock_inventory_log "UFS UIC timing $timing_profile" || return 1
    fi
    expected_probes=21
    if [ "$waiter" = 1 ]; then expected_probes=24; fi
    [ "$timing_profile" = "profile probes=$expected_probes missed=0" ] || return 1
    case $timing_summary in *' complete=1') return 0 ;; *) return 1 ;; esac
}

stock_ufs_uic_trace_dump() {
    printf '0\n' > "$ufs_trace_instance/tracing_on" || return 1
    if [ "${ufs_nop:-no}" = yes ]; then
        stock_ufs_nop_dump
        return $?
    fi
    if [ "${ufs_irq_timing:-no}" = yes ]; then
        stock_ufs_uic_timing_dump
        return $?
    fi
    # Export bounded numeric fields with timestamps, without kernel pointers or task names.
    ufs_uic_output=$("$ufs_trace_bb" awk '
        /entries-in-buffer\/entries-written:/ && match($0, /[0-9]+\/[0-9]+/) {
            split(substr($0, RSTART, RLENGTH), counts, "/")
        }
        /LOST EVENTS/ { lost++ }
        match($0, /[0-9]+\.[0-9]+: uic_(dispatch|sent|read_result|power_result|irq|reply|power_irq): /) {
            split(substr($0, RSTART, RLENGTH), event, ": ")
            body = substr($0, RSTART + RLENGTH)
            if (!sub(/^\([^)]*\) /, "", body) ||
                body !~ /^([a-z][a-z0-9]*=(0x[0-9a-fA-F]+|-?[0-9]+) ?)+$/) {
                invalid++
                next
            }
            if (event[2] == "uic_dispatch" &&
                body ~ /(^| )arg1=0x15600000( |$)/)
                lane_dispatch++
            if (++matched <= 128)
                print event[1], event[2], body
        }
        END {
            if (counts[1] == "") exit 1
            printf "summary entries=%s/%s matches=%d omitted=%d malformed=%d lost=%d lane_dispatch=%d\n",
                counts[1], counts[2], matched, (matched > 128 ? matched - 128 : 0), invalid, lost, lane_dispatch
        }
    ' "$ufs_trace_instance/trace") || return 1
    ufs_uic_summary=
    while IFS= read -r ufs_uic_line; do
        stock_inventory_log "UFS UIC trace $ufs_uic_line" || return 1
        ufs_uic_summary=$ufs_uic_line
    done <<EOF
$ufs_uic_output
EOF
    ufs_uic_profile=$("$ufs_trace_bb" awk '
        $1 ~ /^uic_(dispatch|sent|read_result|power_result|irq|reply|power_irq)$/ {
            found++; missed += $3
        }
        END { printf "profile probes=%d missed=%d", found, missed }
    ' "$ufs_trace_mount/kprobe_profile") || return 1
    stock_inventory_log "UFS UIC trace $ufs_uic_profile" || return 1
    [ "$ufs_uic_profile" = 'profile probes=7 missed=0' ] || return 1
    printf '%s\n' "$ufs_uic_summary" | "$ufs_trace_bb" awk '
        $1 == "summary" {
            split($2, fields, "[=/]")
            split($7, lane, "=")
            if (fields[2] == fields[3] && $3 != "matches=0" &&
                $4 == "omitted=0" && $5 == "malformed=0" && $6 == "lost=0" &&
                lane[1] == "lane_dispatch" && lane[2] > 0) ok=1
        }
        END { exit !ok }
    '
}

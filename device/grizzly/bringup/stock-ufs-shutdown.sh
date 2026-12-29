# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# Runs only in the background after the startup trace has been removed.
stock_ufs_shutdown_arm() {
    case $ufs_shutdown_leaf in ''|0|*[!0-9]*) return 1 ;; esac
    [ ! -e "$ufs_trace_mount/events/grizzly_end" ] &&
        [ -f "$ufs_trace_mount/kprobe_events" ] &&
        printf '0\n' > "$ufs_trace_instance/tracing_on" &&
        printf 'mono\n' > "$ufs_trace_instance/trace_clock" &&
        printf '512\n' > "$ufs_trace_instance/buffer_size_kb" &&
        printf '0\n' > "$ufs_trace_instance/buffer_percent" || return 1

    stock_ufs_shutdown_events
}

stock_ufs_shutdown_events() {
    for side in entry exit; do
        stock_ufs_delivery_event "irq_gia/gia_irq_handler_$side" \
            'dev_name ~ "*3c272040*" && hwirq == 410' || return 1
    done
    stock_ufs_delivery_event irq/irq_handler_entry \
        "CPU == 0 || (irq == $ufs_shutdown_leaf && name == \"ufshcd\")" &&
        stock_ufs_delivery_event power/cpu_idle 'cpu_id == 0' || return 1

    # Reuse the handler and wait sites without rearming the startup filters.
    ufs_delivery=no
    lane_filter='cmd == 2 && (arg1 == 0x81180000 || arg1 == 0xd0850000)'
    stock_ufs_uic_timing_enable || return 1
    # In streaming mode surface overruns as LOST EVENTS in trace_pipe.
    printf '1\n' > "$ufs_trace_instance/options/overwrite" || return 1
    fields='cmd=+0(%x19):u32 arg1=+4(%x19):x32 arg2=+8(%x19):x32 arg3=+12(%x19):x32'
    stock_ufs_uic_add uic_dispatch "__ufshcd_send_uic_cmd+0x88 $fields" "$lane_filter" &&
    stock_ufs_uic_add uic_sent "__ufshcd_send_uic_cmd+0x10c $fields" "$lane_filter" &&
    stock_ufs_uic_add uic_read_result "ufshcd_wait_for_uic_cmd+0x68 $fields ret=%x21:s32" "$lane_filter" &&
    stock_ufs_uic_add uic_irq 'ufshcd_intr+0xe0 status=%x20:x32 enable=%x0:x32' 'status & 0x470' &&
    stock_ufs_uic_add uic_reply 'ufshcd_intr+0x184 cmd=+0(%x27):u32 arg1=+4(%x27):x32 arg2=+8(%x27):x32 arg3=%x0:x32' "$lane_filter" ||
        return 1

    # D1 clk-cpm.ko packs the request in its stack frame. Both return
    # sites precede the sign test of w0. x19/x22 survive the MBA call.
    clk_site=clk_cpm:goog_cpm_clk_send_mba_mail
    clk_fields='lpcm=+40(%x19):u32 id=+44(%x19):u32 op=%x22:u32'
    clk_filter='lpcm == 8 && id == 0'
    stock_ufs_uic_add device_off 'ufs:ufs_google_suspend+0x250 active=+1081(%x19):u8 flags=+2028(%x19):x8' &&
    stock_ufs_uic_add clk_request "$clk_site+0xec $clk_fields cmd=-20(%x29):x32 arg1=-16(%x29):x32" "$clk_filter" &&
    stock_ufs_uic_add clk_transport "$clk_site+0xf4 $clk_fields ret=%x0:s32" "$clk_filter" &&
    stock_ufs_uic_add clk_reply "$clk_site+0x104 $clk_fields ret=%x0:s32" "$clk_filter" ||
        return 1

    # Bracket __ufshcd_wl_suspend and conditional host suspend. The power
    # callback rejoins after an 8118 failure, so require a matching call.
    stock_ufs_uic_add wl_begin 'ufshcd_wl_shutdown+0xa0' &&
    stock_ufs_uic_add wl_end 'ufshcd_wl_shutdown+0xc8' &&
    stock_ufs_uic_add suspend_call 'ufs:ufs_google_suspend+0x108 arg1=%x1:x32 arg3=%x3:x32' &&
    stock_ufs_uic_add suspend_ret 'ufs:ufs_google_suspend+0x110 ret=%x0:s32' &&
    stock_ufs_uic_add power_call 'ufs:ufs_google_pwr_change_notify+0xac arg1=%x1:x32 arg3=%x3:x32' &&
    stock_ufs_uic_add power_join 'ufs:ufs_google_pwr_change_notify+0xb8 ret=%x0:s32' &&
    printf '1\n' > "$ufs_trace_instance/tracing_on"
}

stock_ufs_shutdown_watch() (
    [ "$("$bb" uname -r)" = 6.12.81-android16-6-gf5369e7496cb-ab16467452-4k ] &&
        "$bb" awk '$1=="ufs" && $5=="Live" {live=1}
            $1=="clk_cpm" && $5=="Live" {clk=1} END {exit !(live && clk)}' /proc/modules &&
        read -r uptime _ < /proc/uptime || exit 1
    delay=$((117 - ${uptime%%.*}))
    [ "$delay" -ge 0 ] && "$bb" sleep "$delay" || exit 1
    ufs_trace_bb=$bb
    ufs_trace_mount=/grizzly-inventory/ufs-end
    ufs_trace_instance=$ufs_trace_mount/instances/grizzly-end
    ufs_trace_events=$ufs_trace_instance/events
    ufs_uic_group=grizzly_end
    ufs_uic_probes=
    "$bb" mkdir -m 0700 "$ufs_trace_mount" || exit 1
    trap 'stock_ufs_power_trace_close || stock_inventory_log "shutdown cleanup failed"' EXIT
    ufs_trace_state=directory
    "$bb" mount -t tracefs -o nosuid,nodev,noexec,mode=0700 tracefs "$ufs_trace_mount" || exit 1
    ufs_trace_state=mounted
    "$bb" mkdir "$ufs_trace_instance" || exit 1
    ufs_trace_state=instance
    if ! stock_ufs_shutdown_arm || ! (
        cd "$ufs_trace_instance" && /grizzly-inventory/ufs-shutdown "$ufs_shutdown_leaf"
    ); then
        stock_inventory_log "UFS shutdown arm or stream incomplete"
    fi
)

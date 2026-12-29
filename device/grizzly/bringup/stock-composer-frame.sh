# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# shellcheck disable=SC2016,SC2154
# D1 4 KiB vs_drm only. Label writes by the calling instruction.
# E/C have a CRTC pointer in x2. Never fetch it. H saves the enable flag.
stock_frame_sites='
        E:vs_dc_enable+0x21c
        C:vs_dc_commit+0x560
        H:dc_hw_enable_shadow_register+0x40
        L:dc_hw_enable_shadow_register+0xb0
        D:dc_hw_enable_shadow_register+0x298
        B:dc_hw_enable_shadow_register+0x350
        S:dc_hw_enable_shadow_register+0x3b4
        P:dc_hw_start_trigger+0x1d4
        A:dc_hw_get_be_interrupt+0xac
        M:online_trigger+0x148
        N:online_trigger+0x214
        O:online_trigger+0x1a0
        R:online_trigger+0x268
        T:dc_hw_start_trigger+0x388
        X:dc_hw_start_trigger+0xac
        F:vs_crtc_enable_vblank+0x68
        W:vs_drm_vblank_enable_work_thread+0x54
        G:vs_dc_enable_vblank+0x28
        V:dc_hw_enable_vblank_irqs+0x208
        I:dc_be_isr+0x54
        Z:dc_hw_get_be_interrupt+0x150
'

stock_te_sites='
        on vs_drm:vs_crtc_atomic_enable+0x324
        on_end vs_drm:vs_crtc_atomic_enable+0x328
        flush vs_drm:vs_crtc_atomic_flush+0x48
        flush_ret vs_drm:vs_crtc_atomic_flush+0x4c a=%x0:x32
        tail vs_drm:vs_drm_atomic_commit_tail+0x3b0
        tail_ret vs_drm:vs_drm_atomic_commit_tail+0x3b4 a=%x0:x32
        tail_put vs_drm:vs_drm_atomic_commit_tail+0x40c
        panel gs_panel:gs_panel_wait_for_vsync_done+0x34
        outer gs_panel:gs_panel_wait_for_vsync_done+0x38 a=%x0:x32
        wait gs_panel:gs_panel_wait_for_vsync_done+0x68
        done gs_panel:gs_panel_wait_for_vsync_done+0x6c
        put gs_panel:gs_panel_wait_for_vsync_done+0x70
        put_end gs_panel:gs_panel_wait_for_vsync_done+0x74
        inner drm_wait_one_vblank+0x50 a=%x19:x32 b=%x0:x32
        base drm_wait_one_vblank+0x98 a=%x25:x64 b=%x8:x64
        compare drm_wait_one_vblank+0x10c a=%x25:x64 b=%x8:x64
        finish drm_wait_one_vblank+0x158 a=%x0:x32
        drop drm_wait_one_vblank+0x174 a=%x1:x32
        enable vs_drm:dc_hw_enable_vblank_irqs+0x1d4 a=%x1:x32 b=%x2:x32 c=%x20:x32 d=%x25:x32 e=%x28:x32
        clear vs_drm:dc_hw_enable_vblank_irqs+0x104 a=%x1:x32 b=%x2:x32
        reset vs_drm:vs_dc_pm_runtime_suspend+0x15c
        check vs_drm:vs_dc_check_interrupts+0x30
        other vs_drm:dc_isr+0x28
        read vs_drm:dc_hw_get_interrupt+0x30
        dispatch vs_drm:vs_dc_handle_interrupts+0xd4
        be vs_drm:dc_be_isr+0xb8
        rise vs_drm:dc_handle_per_display_interrupts+0x12c a=%x21:x32 b=%x19:x32 c=%x8:x32
        fall vs_drm:dc_handle_per_display_interrupts+0x20c a=%x21:x32 b=%x19:x32 c=%x8:x32
        select_r vs_drm:dc_handle_per_display_interrupts+0x1d4 a=%x22:x32
        select_f vs_drm:dc_handle_per_display_interrupts+0x234 a=%x8:x32
        call_r vs_drm:dc_handle_per_display_interrupts+0x1e0 a=%x21:x32
        ret_r vs_drm:dc_handle_per_display_interrupts+0x1e4 a=%x0:x32
        call_f vs_drm:dc_handle_per_display_interrupts+0x248 a=%x21:x32
        ret_f vs_drm:dc_handle_per_display_interrupts+0x24c a=%x0:x32
        call_v vs_drm:dc_handle_per_display_interrupts+0x1a0 a=%x21:x32
        ret_v vs_drm:dc_handle_per_display_interrupts+0x1a4 a=%x0:x32
        update drm_handle_vblank+0x74 a=%x22:x32
        wake drm_handle_vblank+0x90 a=%x22:x32
        add drm_update_vblank_count+0x1bc a=%x20:x32 b=%x23:x32
        pm_begin vs_drm:vs_dc_pm_runtime_resume+0x18
        pm_iso vs_drm:vs_dc_pm_runtime_resume+0x74
        pm_end vs_drm:vs_dc_pm_runtime_resume+0x128 a=%x0:x32
        pm_vote vs_drm:vs_crtc_atomic_enable+0x11c a=%x22:x32
        pm_get vs_drm:vs_crtc_atomic_enable+0x1e8
        pm_got vs_drm:vs_crtc_atomic_enable+0x1ec a=%x0:x32
        pm_active vs_drm:vs_crtc_enable_vblank+0x38 a=%x0:x32
        pm_queue vs_drm:vs_crtc_enable_vblank+0xa0
        pm_worker vs_drm:vs_drm_vblank_enable_work_thread+0x28
        ph_pre gs_panel:gs_panel_bridge_pre_enable+0x64 a=%x8:x32
        ph_prepare gs_panel:gs_panel_bridge_pre_enable+0xbc
        ph_pre_end gs_panel:gs_panel_bridge_pre_enable+0xc0
        ph_power gs_panel:gs_panel_prepare_with_reset+0x14
        ph_power_ret gs_panel:gs_panel_prepare_with_reset+0x18 a=%x0:x32
        ph_reset gs_panel:gs_panel_reset_helper_pre_enable+0x14
        ph_reset_end gs_panel:gs_panel_reset_helper_pre_enable+0x18
        ph_prepared gs_panel:gs_panel_prepare_with_reset+0x20
        ph_bridge gs_panel:gs_panel_bridge_enable+0x7a0 a=%x8:x32
        ph_keep gs_panel:gs_panel_bridge_enable+0x7b8 a=%x0:x32
        ph_change gs_panel:gs_panel_bridge_enable+0x7c8 a=%x0:x32
        ph_disabled gs_panel:gs_panel_bridge_enable+0x7e8
        ph_enable gs_panel:gs_panel_bridge_enable+0x80c
        ph_init gs_panel:gs_panel_first_enable_helper+0x30 a=%x8:x32
        ph_fast gs_panel:gs_panel_first_enable_helper+0x34
        ph_result gs_panel:gs_panel_first_enable_helper+0x2b0 a=%x21:x32
        ph_state panel_gs_pkcgda:pkcgda_enable+0x78 a=%x25:x32
        ph_helper panel_gs_pkcgda:pkcgda_enable+0x94
        ph_return panel_gs_pkcgda:pkcgda_enable+0x98 a=%x0:x32
        ph_gate panel_gs_pkcgda:pkcgda_enable+0xb8 a=%x8:x32
        fs_flags vs_drm:vs_crtc_atomic_flush+0x40 a=%x8:x32
        fs_skip vs_drm:vs_crtc_atomic_flush+0x68 a=%x8:x32
        fs_arm vs_drm:vs_crtc_atomic_flush+0x124
        fs_move vs_drm:vs_dc_commit+0x494
        fs_tail vs_drm:vs_drm_atomic_commit_tail+0x11d0
        fs_test drm_atomic_helper_fake_vblank+0x64 a=%x9:x32
        fs_fake drm_atomic_helper_fake_vblank+0x80
        fs_fake_end drm_atomic_helper_fake_vblank+0x84
        fs_frame vs_drm:vs_crtc_handle_frm_start+0x5c
        fs_frame_end vs_drm:vs_crtc_handle_frm_start+0x60
        fs_timeout vs_drm:vs_crtc_wait_for_flip_done+0x2a4
        fs_timeout_end vs_drm:vs_crtc_wait_for_flip_done+0x2a8
        fs_disable vs_drm:vs_crtc_atomic_disable+0x1cc
        fs_disable_end vs_drm:vs_crtc_atomic_disable+0x1d0
        fs_off vs_drm:vs_crtc_enter_power_off+0x144
        fs_off_end vs_drm:vs_crtc_enter_power_off+0x148
        fs_plain drm_send_event_helper+0x7c
        fs_plain_end drm_send_event_helper+0x80
        fs_stamp drm_send_event_helper+0xc4
        fs_stamp_end drm_send_event_helper+0xc8
'

# The restricted boot has busybox, not necessarily a PATH tool; tests run bare.
frame_tool() {
    if [ -n "${bb:-}" ]; then "$bb" "$@"; else "$@"; fi
}

stock_frame_site_count() (
    count=2  # grc_pending and grc_mode
    while read -r name _; do
        [ -n "$name" ] && count=$((count + 1))
    done <<EOF_COUNT
$stock_te_sites
EOF_COUNT
    for _spec in $stock_frame_sites; do count=$((count + 1)); done
    printf '%s' "$count"
)

stock_frame_site_names() {
    printf '%s\n' grc_pending grc_mode
    while read -r name _; do
        [ -n "$name" ] && printf 'gte_%s\n' "$name"
    done <<EOF_NAMES
$stock_te_sites
EOF_NAMES
    for _spec in $stock_frame_sites; do printf 'grc_%s\n' "${_spec%%:*}"; done
}

stock_frame_probes() {
    # Fail closed on a partial registration: exactly the audited site count must land.
    before=$(frame_tool wc -l < "$composer_tracefs/kprobe_events") || return 1
    while read -r name symbol args; do
        [ -n "$name" ] || continue
        printf 'p:grizzly_frame/gte_%s %s %s\n' "$name" "$symbol" "$args" >> "$composer_tracefs/kprobe_events" || return 1
    done <<EOF_TE
$stock_te_sites
EOF_TE
    for spec in $stock_frame_sites; do
        code=${spec%%:*}
        case $code in
            F|W|G|I) args='' ;;
            Z) args='word=%x0:x32 status=%x22:x32 offset=%x25:x32 one=%x26:x32 two=%x28:x32' ;;
            E|C) args='arg=%x1:x8' ;;
            H) args='arg=%x1:x8 val=%x2:x8' ;;
            *) args='arg=%x1:x32 val=%x2:x32' ;;
        esac
        printf 'p:grizzly_frame/grc_%s vs_drm:%s %s\n' "$code" "${spec#*:}" "$args" >> "$composer_tracefs/kprobe_events" || return 1
    done
    # Copy the existing ISR result and only the presence of a kernel mode blob.
    printf '%s\n' 'p:grizzly_frame/grc_pending vs_drm:dc_hw_get_be_interrupt+0x98 value=%x0:x32 bank=%x21:x32' >> "$composer_tracefs/kprobe_events" &&
        printf '%s\n' 'p:grizzly_frame/grc_mode drm_atomic_set_mode_prop_for_crtc blob=%x1:x64' >> "$composer_tracefs/kprobe_events" || return 1
    after=$(frame_tool wc -l < "$composer_tracefs/kprobe_events") || return 1
    want=$(stock_frame_site_count) || return 1
    [ $((after - before)) -eq "$want" ] || return 1
    # A count alone would accept one name registered twice and another lost.
    stock_frame_site_names | while read -r registered; do
        frame_tool grep -q "^p:grizzly_frame/$registered " "$composer_tracefs/kprobe_events" || exit 1
    done
}

stock_frame_cleanup() (
    ring=$composer_tracefs/instances/grizzly_frame
    [ "${frame_owned:-}" = yes ] || return 0
    printf '0\n' > "$ring/tracing_on" || :
    printf '0\n' > "$ring/events/enable" || :
    "$bb" rmdir "$ring" || :
    for site in mode submit returned; do
        printf '%s\n' "-:grizzly_frame/$site" >> "$composer_tracefs/uprobe_events" || :
    done
    for spec in $stock_frame_sites; do
        printf '%s\n' "-:grizzly_frame/grc_${spec%%:*}" >> "$composer_tracefs/kprobe_events" || :
    done
    while read -r name rest; do
        [ -n "$name" ] || continue
        printf '%s\n' "-:grizzly_frame/gte_$name" >> "$composer_tracefs/kprobe_events" || :
    done <<EOF_TE
$stock_te_sites
EOF_TE
    for site in grc_pending grc_mode; do
        printf '%s\n' "-:grizzly_frame/$site" >> "$composer_tracefs/kprobe_events" || :
    done
)

stock_frame_arm() {
    # Binder arm already verified the D1 HAL hash and defined the client probes.
    "$bb" awk '
        $3 == "dc_hw_get_be_interrupt" && $4 == "[vs_drm]" { pending++ }
        NF == 3 && $3 == "drm_atomic_set_mode_prop_for_crtc" { mode++ }
        END { exit !(pending == 1 && mode == 1) }
    ' /proc/kallsyms || return 1
    # Resolve registered BE leaves each boot. Put output-0 frame start,
    # rising TE and falling TE first. Only the first can qualify a frame.
    composer_display_irq=$("$bb" awk '
        $1 ~ /^[0-9]+:$/ && $NF == "f600000.dc9x00:dpu_be@80000" {
            sub(/:$/, "", $1)
            if ($1+0 < 1 || $1+0 > 65535 || ids[$1+0]++) bad=1
            found=0
            for (i=2; i+3<NF; i++) {
                if ($i != "GIA" || $(i+1) !~ /^[0-9]+$/ || $(i+2) != "Level") continue
                parent=$(i+3)
                pin=$(i+1)+0
                if ((parent != "-dpu_multicast_aggr_1@f46e020" &&
                     parent != "-dpu_multicast_aggr_2@f46e040") ||
                    pin > 31 || seen[parent,pin]++) bad=1
                found++
                if (parent == "-dpu_multicast_aggr_1@f46e020" && pin == 4) start=$1
                else if (parent == "-dpu_multicast_aggr_1@f46e020" && pin == 9) rise=$1
                else if (parent == "-dpu_multicast_aggr_2@f46e040" && pin == 9) fall=$1
                else rest=rest "," $1
            }
            if (found != 1) bad=1
            count++
        }
        END {
            if (bad || !start || !rise || !fall || count > 22) exit 1
            print start "," rise "," fall rest
        }
    ' /proc/interrupts) || {
        stock_inventory_log 'Invalid stock BE interrupt map'
        return 1
    }
    [ ! -e "$composer_tracefs/events/grizzly_frame" ] &&
        "$bb" mkdir "$composer_tracefs/instances/grizzly_frame" || return 1
    frame_owned=yes
    stock_frame_enable
}

stock_frame_enable() (
    ring=$composer_tracefs/instances/grizzly_frame
    hal=/grizzly-composer-root/vendor/bin/hw/android.hardware.composer.drm-hwc3-service
    printf '0\n' > "$ring/tracing_on" &&
        printf 'mono\n' > "$ring/trace_clock" &&
        printf '1\n' > "$ring/options/record-tgid" &&
        printf '0\n' > "$ring/options/overwrite" &&
        printf '4096\n' > "$ring/buffer_size_kb" || return 1
    stock_frame_probes || return 1
        printf 'blob != 0\n' > "$ring/events/grizzly_frame/grc_mode/filter" &&
        printf 'p:grizzly_frame/mode %s:0xa4af8 id=%%x2:u32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
        printf 'p:grizzly_frame/submit %s:0xa529c flags=%%x2:x32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
        printf 'p:grizzly_frame/returned %s:0xa52a0 rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" || return 1
    filter=$(printf '%s\n' "$composer_display_irq" | "$bb" awk '{gsub(/,/, " || irq == "); print $0}') || return 1
    [ -n "$filter" ] || return 1
    for site in irq_handler_entry irq_handler_exit; do
        printf 'irq == %s\n' "$filter" > "$ring/events/irq/$site/filter" &&
            printf '1\n' > "$ring/events/irq/$site/enable" || return 1
    done
    for site in dma_fence_init dma_fence_signaled; do
        printf '%s\n' 'driver == "vs-drm"' > "$ring/events/dma_fence/$site/filter" &&
            printf '1\n' > "$ring/events/dma_fence/$site/enable" || return 1
    done
    for site in hal_init client_create client_error_a client_error_b client_ok; do
        printf '1\n' > "$ring/events/grizzly_binder/$site/enable" || return 1
    done
    printf '1\n' > "$ring/events/grizzly_frame/enable" &&
        printf '1\n' > "$ring/tracing_on"
)

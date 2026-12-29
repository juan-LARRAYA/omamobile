# SPDX-License-Identifier: MIT
# Sourced by stock-inventory-init only for the guarded stock D1 Composer run.
# shellcheck disable=SC2016,SC2154

stock_composer_event() {
    composer_event=$composer_instance/events/$1
    if [ "$#" = 2 ]; then
        printf '%s\n' "$2" > "$composer_event/filter" || return 1
    fi
    printf '1\n' > "$composer_event/enable"
}

stock_composer_probe() {
    printf '%s\n' "$1:$composer_group/$2 $3" >> "$composer_tracefs/kprobe_events" || return 1
    composer_probes="$composer_probes $2"
    stock_composer_event "$composer_group/$2"
}

stock_composer_trace_cleanup() {
    if [ -d "$composer_instance" ]; then
        printf '0\n' > "$composer_instance/tracing_on" || :
        "$bb" rmdir "$composer_instance" || :
    fi
    for composer_probe in $composer_probes; do
        printf '%s\n' "-:$composer_group/$composer_probe" >> "$composer_tracefs/kprobe_events" || :
    done
    "$bb" umount "$composer_tracefs"
}

stock_composer_trace_arm() {
    composer_tracefs=/grizzly-composer/tracefs
    composer_group=grizzly_composer
    composer_instance=$composer_tracefs/instances/$composer_group
    composer_probes=
    [ "$("$bb" uname -r)" = 6.12.81-android16-6-gf5369e7496cb-ab16467452-4k ] ||
        return 1

    # Built-in DRM probes must resolve uniquely. The vendor probe registers
    # against the exact stock vs_drm module when the audited loader inserts it.
    "$bb" awk '
        $1 == "vs_drm" { display++ }
        END { exit (display != 0) }
    ' /proc/modules &&
        "$bb" awk '
        NF == 3 && $3 == "drm_mode_atomic_ioctl" { atomic++ }
        NF == 3 && $3 == "drm_atomic_set_mode_prop_for_crtc" { mode++ }
        END { exit !(atomic == 1 && mode == 1) }
    ' /proc/kallsyms || return 1

    "$bb" mkdir -m 0700 "$composer_tracefs" &&
        "$bb" mount -t tracefs -o nosuid,nodev,noexec tracefs "$composer_tracefs" || return 1
    if [ -e "$composer_tracefs/events/$composer_group" ] || [ -e "$composer_instance" ]; then
        "$bb" umount "$composer_tracefs"
        return 1
    fi
    # The DRM ioctl trace reads the flags in its normal kernel argument
    # buffer. The BE probe copies a value already returned in w0.
    if ! { "$bb" mkdir "$composer_instance" &&
           printf '0\n' > "$composer_instance/tracing_on" &&
           printf 'mono\n' > "$composer_instance/trace_clock" &&
           printf '1\n' > "$composer_instance/options/record-tgid" &&
           printf '0\n' > "$composer_instance/options/overwrite" &&
           printf '4096\n' > "$composer_instance/buffer_size_kb" &&
           stock_composer_probe p grc_pending 'vs_drm:dc_hw_get_be_interrupt+0x98 value=%x0:x32' &&
           stock_composer_probe p grc_atomic 'drm_mode_atomic_ioctl flags=+0(%x1):x32' &&
           stock_composer_probe r32 grc_atomic_exit 'drm_mode_atomic_ioctl result=$retval:s32' &&
           stock_composer_probe p grc_mode 'drm_atomic_set_mode_prop_for_crtc blob=%x1:x64' &&
           stock_composer_event dma_fence/dma_fence_init 'driver == "vs-drm"' &&
           stock_composer_event dma_fence/dma_fence_signaled 'driver == "vs-drm"' &&
           printf '1\n' > "$composer_instance/tracing_on"; }; then
        stock_composer_trace_cleanup
        return 1
    fi
    stock_inventory_log 'Composer trace armed before vs_drm'
}

stock_composer_trace_start() {
    if ! "$bb" awk '
        $3 == "dc_hw_get_be_interrupt" && $4 == "[vs_drm]" { pending++ }
        END { exit (pending != 1) }
    ' /proc/kallsyms || ! composer_probe_log=$("$bb" dmesg) ||
        printf '%s\n' "$composer_probe_log" |
        "$bb" grep -Fq 'Failed to re-register probe grc_pending on vs_drm:'; then
        stock_inventory_log 'Composer trace could not verify the deferred BE probe'
        stock_composer_trace_cleanup
        return 1
    fi
    unset composer_probe_log

    # Linux can assign a different IRQ number in the restricted boot. The BE
    # has many leaves; output-0 frame-start is inner SGIA input 4 at f46e020.
    composer_display_irq=$("$bb" awk '
        $1 ~ /^[0-9]+:$/ && $NF == "f600000.dc9x00:dpu_be@80000" {
            for (i=2; i+3<NF; i++) {
                if ($i == "GIA" && $(i+1) == "4" && $(i+2) == "Level" &&
                    $(i+3) == "-dpu_multicast_aggr_1@f46e020") {
                    sub(/:$/, "", $1); irq=$1; count++; break
                }
            }
        }
        END { if (count != 1) exit 1; print irq }
    ' /proc/interrupts) || {
        stock_inventory_log 'Composer trace needs one bound stock output-0 frame-start IRQ'
        stock_composer_trace_cleanup
        return 1
    }
    if ! { stock_composer_event irq/irq_handler_entry "irq == $composer_display_irq" &&
           stock_composer_event irq/irq_handler_exit "irq == $composer_display_irq" &&
           /grizzly-composer/trace-collector start "$composer_display_irq"; }; then
        stock_composer_trace_cleanup
        return 1
    fi
    stock_inventory_log 'Composer trace collector armed for 80-second boottime export'
}

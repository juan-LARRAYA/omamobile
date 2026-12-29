# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# Sourced by stock-inventory-init only for the guarded stock D1 Composer run.
# A prepended frame helper opts the v79 archive into passive display tracing.
# shellcheck disable=SC2016,SC2154

stock_composer_trace_cleanup() {
    if command -v stock_frame_cleanup >/dev/null; then
        stock_frame_cleanup
    fi
    for ring in "$composer_binder_instance" "$composer_retry_instance"; do
        if [ -d "$ring" ]; then
            printf '0\n' > "$ring/tracing_on" || :
            if [ -f "$ring/events/grizzly_binder/enable" ]; then
                printf '0\n' > "$ring/events/grizzly_binder/enable" || :
            fi
            "$bb" rmdir "$ring" || :
        fi
    done
    if [ -d "$composer_egl_instance" ]; then
        printf '0\n' > "$composer_egl_instance/tracing_on" || :
        if [ -f "$composer_egl_instance/events/grizzly_fatal/fatal_log/enable" ]; then
            printf '0\n' > "$composer_egl_instance/events/grizzly_fatal/fatal_log/enable" || :
        fi
        for probe in context_failure context_attribute context_api variant_result; do
            if [ -f "$composer_egl_instance/events/grizzly_egl/$probe/enable" ]; then
                printf '0\n' > "$composer_egl_instance/events/grizzly_egl/$probe/enable" || :
            fi
        done
        for site in 33a5c 33ab0 33dd8 33e2c 33e80 33ed4 33f28 34038 3408c 340e0 34300 34354 343a8 343fc; do
            if [ -f "$composer_egl_instance/events/grizzly_egl/bad_attr_$site/enable" ]; then
                printf '0\n' > "$composer_egl_instance/events/grizzly_egl/bad_attr_$site/enable" || :
            fi
        done
        "$bb" rmdir "$composer_egl_instance" || :
    fi
    if [ -d "$composer_fatal_instance" ]; then
        printf '0\n' > "$composer_fatal_instance/tracing_on" || :
        if [ -f "$composer_fatal_instance/events/grizzly_fatal/fatal_log/enable" ]; then
            printf '0\n' > "$composer_fatal_instance/events/grizzly_fatal/fatal_log/enable" || :
        fi
        "$bb" rmdir "$composer_fatal_instance" || :
    fi
    if [ -f "$composer_tracefs/kprobe_events" ]; then
        for probe in ctx_register ctx_empty ctx_lookup; do
            if [ -d "$composer_tracefs/events/grizzly_binder/$probe" ]; then
                printf '%s\n' "-:grizzly_binder/$probe" >> "$composer_tracefs/kprobe_events" || :
            fi
        done
    fi
    if [ -f "$composer_tracefs/uprobe_events" ]; then
        for probe in vendor_open vendor_fd vendor_ping system_open system_fd system_ping color_call color_return \
                color_add color_added color_check color_found color_missing \
                color_status hal_init hal_plugin hal_loader hal_device \
                hal_no_device hal_initialized hal_publish hal_published hal_join \
                ndk_manager ndk_acquired ndk_add ndk_added \
                prop_stat prop_dir prop_access prop_metadata prop_nodes \
                prop_serialized prop_contexts prop_init \
                sm_once sm_resolved sm_installed sm_wait_enter \
                sm_wait_done sm_recheck sm_access \
                sm_process sm_process_done sm_driver_access sm_atfork \
                sm_atfork_done sm_lock sm_locked sm_context \
                sm_rpc sm_connected sm_retry \
                client_create client_error_a client_error_b client_ok; do
            if [ -d "$composer_tracefs/events/grizzly_binder/$probe" ]; then
                printf '%s\n' "-:grizzly_binder/$probe" >> "$composer_tracefs/uprobe_events" || :
            fi
        done
        printf '%s\n' '-:grizzly_fatal/fatal_log' >> "$composer_tracefs/uprobe_events" || :
        for probe in context_failure context_attribute context_api variant_result; do
            printf '%s\n' "-:grizzly_egl/$probe" >> "$composer_tracefs/uprobe_events" || :
        done
        for site in 33a5c 33ab0 33dd8 33e2c 33e80 33ed4 33f28 34038 3408c 340e0 34300 34354 343a8 343fc; do
            printf '%s\n' "-:grizzly_egl/bad_attr_$site" >> "$composer_tracefs/uprobe_events" || :
        done
    fi
    if [ -d "$composer_instance" ]; then
        printf '0\n' > "$composer_instance/tracing_on" || :
        "$bb" rmdir "$composer_instance" || :
    fi
    for probe in enter exit main_enter main_exit creds_file creds_mount creds_result selinux_result parent_context sid_context sidtab_context setns_enter ns_switch_seen ns_switch setns_result parent_transition kernel_transition transition_result nnp_result avc_args avc_result check_result file_creds_result interpreter_enter interpreter_exit; do
        printf '%s\n' "-:grizzly_exec/$probe" >> "$composer_tracefs/kprobe_events" || :
    done
    "$bb" umount "$composer_tracefs"
}

# All fourteen direct EGL_BAD_ATTRIBUTE assignments in the exact D1
# IMGeglCreateContext. Offset 0x33ba0 only compares a variant result to
# 0x3004; it does not assign that error and is sampled separately below.
stock_composer_bad_attr_arm() {
    for site in 33a5c 33ab0 33dd8 33e2c 33e80 33ed4 33f28 34038 3408c 340e0 34300 34354 343a8 343fc; do
        printf 'p:grizzly_egl/bad_attr_%s %s:0x%s comm=$comm\n' \
            "$site" "$composer_egl_lib" "$site" >> "$composer_tracefs/uprobe_events" || return 1
        printf '%s\n' 'comm == "RenderEngine"' > \
            "$composer_egl_instance/events/grizzly_egl/bad_attr_$site/filter" || return 1
        printf '1\n' > \
            "$composer_egl_instance/events/grizzly_egl/bad_attr_$site/enable" || return 1
    done
}

# Match the inner D1 inodes. The vendor library can select the system
# driver, so trace the actual __open_2 argument and signed result in both.
stock_composer_binder_arm() (
    vendor=/grizzly-composer-root/vendor/lib64/libbinder.so
    system=/grizzly-composer-root/system/lib64/libbinder.so
    color=/grizzly-composer-root/vendor/lib64/libdisplaycolor.so
    hal=/grizzly-composer-root/vendor/bin/hw/android.hardware.composer.drm-hwc3-service
    ndk=/grizzly-composer-root/system/lib64/libbinder_ndk.so
    libc=/grizzly-composer-root/mnt/grizzly-composer/apex/com.android.runtime/lib64/bionic/libc.so
    for lib in "$libc" "$vendor" "$system" "$ndk" "$color" "$hal"; do
        [ -f "$lib" ] && [ ! -L "$lib" ] || return 1
    done
    [ "$("$bb" sha256sum < "$libc")" = '5993e246dbad76466df543bbecbeb25ebc106981c4f44229c6fe49e69bf22fcf  -' ] &&
    [ "$("$bb" sha256sum < "$vendor")" = '57c95e14f7d58943404af478b7f1d7d9d637958e919fee54293c3c60b4cb9aee  -' ] &&
    [ "$("$bb" sha256sum < "$ndk")" = '4a875a751dd5e382aab626c03932ce5d7e2a255dbde43607d32a120ca0741ef4  -' ] &&
    [ "$("$bb" sha256sum < "$system")" = '45ef8c2b9caa41e01a9af8ae2122acaf0b90dc62273358616b2b65297237c8a1  -' ] &&
    [ "$("$bb" sha256sum < "$color")" = '70e3b496005a80cf2cfa49dae646aedbe2cd99416a4f8c6562a3ad4d1ac9793d  -' ] || return 1
    [ "$("$bb" sha256sum < "$hal")" = 'b8b3b9eaf6bbb2e46661b74656fb2ac1a136491ff26e0acfae65819c90080441  -' ] || return 1
    for ring in "$composer_binder_instance" "$composer_retry_instance"; do
        "$bb" mkdir "$ring" &&
        printf '0\n' > "$ring/tracing_on" &&
        printf 'mono\n' > "$ring/trace_clock" &&
        printf '0\n' > "$ring/options/overwrite" || return 1
    done
    ring=$composer_binder_instance
    retry=$composer_retry_instance
    printf '256\n' > "$ring/buffer_size_kb" &&
    printf '64\n' > "$retry/buffer_size_kb" || return 1
    # transact + 4 skips PACIASP with w1 and w2 still intact.
    for side in vendor system; do
        case "$side" in
            vendor) lib=$vendor; before=6effc; after=6f000; ping=82f44 ;;
            system) lib=$system; before=7a280; after=7a284; ping=90b84 ;;
        esac
        printf 'p:grizzly_binder/%s_open %s:0x%s driver=+0(%%x0):string\n' "$side" "$lib" "$before" >> "$composer_tracefs/uprobe_events" &&
        printf 'p:grizzly_binder/%s_fd %s:0x%s fd=%%x0:s32\n' "$side" "$lib" "$after" >> "$composer_tracefs/uprobe_events" &&
        printf 'p:grizzly_binder/%s_ping %s:0x%s handle=%%x1:u32 code=%%x2:u32\n' "$side" "$lib" "$ping" >> "$composer_tracefs/uprobe_events" &&
        printf '%s\n' 'handle == 0 && code == 1599098439' > "$retry/events/grizzly_binder/${side}_ping/filter" || return 1
    done
    printf 'p:grizzly_binder/color_call %s:0x4ac28\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/color_return %s:0x4ac2c\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    # Trace the two lookup branches instead of recording Binder pointers.
    printf 'p:grizzly_binder/color_add %s:0x4ac88\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/color_added %s:0x4ac8c rc=%%x0:s32\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/color_check %s:0x4ace0\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/color_found %s:0x4acec\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/color_missing %s:0x4ad08\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/color_status %s:0x4ad3c rc=%%x19:s32\n' "$color" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_init %s:0x1069a8\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_plugin %s:0x155b2c\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_loader %s:0x9eb84 rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_device %s:0x106d58\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_no_device %s:0x1072e0\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_initialized %s:0x1069ac rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_publish %s:0x106ab0\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_published %s:0x106ab4 rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/hal_join %s:0x106bd0\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/client_create %s:0xf5224\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/client_error_a %s:0xf5440 rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/client_error_b %s:0xf5564 rc=%%x0:s32\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/client_ok %s:0xf5630\n' "$hal" >> "$composer_tracefs/uprobe_events" &&
    # Shared system libraries. Match the publishing thread offline.
    printf 'p:grizzly_binder/ndk_manager %s:0x23a74\n' "$ndk" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/ndk_acquired %s:0x23a78\n' "$ndk" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/ndk_add %s:0x23ab8\n' "$ndk" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/ndk_added %s:0x23abc rc=%%x0:s32\n' "$ndk" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_once %s:0x64080\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_resolved %s:0x64084\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_installed %s:0x74cd8 rc=%%x0:u8\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    # The retry jumps to 0x74d30. Neither marker fires on that edge.
    printf 'p:grizzly_binder/sm_wait_enter %s:0x74d00\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_wait_done %s:0x74da4\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    # Runtime APEX libc initialization results only. Never fetch property data.
    printf 'p:grizzly_binder/prop_stat %s:0x7950c rc=%%x0:s32\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    # D1 passes sp to stat with x29 = sp + 144. Only the successful
    # S_IFDIR path reaches the nop before access. Fetch no file contents.
    printf 'p:grizzly_binder/prop_dir %s:0x79524 dev=-144(%%x29):u64 ino=-136(%%x29):u64 mode=-128(%%x29):u32 uid=-120(%%x29):u32 gid=-116(%%x29):u32\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/prop_access %s:0x79534 rc=%%x0:s32\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/prop_metadata %s:0x786a0 rc=%%x0:u8\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/prop_nodes %s:0x786ac rc=%%x0:u8\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/prop_serialized %s:0x78744 rc=%%x0:u8\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/prop_contexts %s:0x7947c rc=%%x0:u8\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/prop_init %s:0x8a454 rc=%%x0:s32\n' "$libc" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_recheck %s:0x74de4 rc=%%x0:u8\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_access %s:0x74b4c rc=%%x0:s32\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_process %s:0x74b94\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_process_done %s:0x74b98\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_driver_access %s:0x7a168 rc=%%x0:s32\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_atfork %s:0x7a1a0\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_atfork_done %s:0x7a1a4 rc=%%x0:s32\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_lock %s:0x7a1b0\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_locked %s:0x7a1b4\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_context %s:0x74e40\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_rpc %s:0xa2f0c\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_connected %s:0xa2f10 rc=%%x0:s32\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    printf 'p:grizzly_binder/sm_retry %s:0x7509c\n' "$system" >> "$composer_tracefs/uprobe_events" &&
    # D1 only, after the context mutex unlocks. x24 holds the kernel copy
    # of the transaction header. Never fetch the Parcel or the node pointer.
    printf '%s\n' 'p:grizzly_binder/ctx_register binder_ioctl_set_ctx_mgr+0xf8 ctx=+0(+64(%x23)):string rc=%x19:s32' >> "$composer_tracefs/kprobe_events" &&
    printf '%s\n' 'p:grizzly_binder/ctx_empty binder_transaction+0x4fc4 ctx=+0(+64(%x21)):string handle=+0(%x24):u32 code=+16(%x24):u32' >> "$composer_tracefs/kprobe_events" &&
    printf '%s\n' 'p:grizzly_binder/ctx_lookup binder_transaction+0x2350 ctx=+0(+64(%x21)):string handle=+0(%x24):u32 code=+16(%x24):u32 result=%x19:u32' >> "$composer_tracefs/kprobe_events" || return 1
    for probe in ctx_empty ctx_lookup; do
        printf '%s\n' 'handle == 0 && code == 1599098439' > "$retry/events/grizzly_binder/$probe/filter" || return 1
    done
    # Route repeated lookups away from startup before either clock starts recording.
    printf '1\n' > "$ring/events/grizzly_binder/enable" || return 1
    for probe in vendor_ping system_ping ctx_empty ctx_lookup sm_resolved \
            sm_recheck sm_access sm_process_done sm_context sm_rpc sm_connected sm_retry; do
        printf '0\n' > "$ring/events/grizzly_binder/$probe/enable" &&
        printf '1\n' > "$retry/events/grizzly_binder/$probe/enable" || return 1
    done
    printf '1\n' > "$retry/tracing_on" &&
    printf '1\n' > "$ring/tracing_on"
)

stock_composer_trace_arm() {
    composer_tracefs=/grizzly-composer/tracefs
    composer_instance=$composer_tracefs/instances/grizzly_composer
    composer_fatal_instance=$composer_tracefs/instances/grizzly_composer_fatal
    composer_binder_instance=$composer_tracefs/instances/grizzly_composer_binder
    composer_retry_instance=$composer_tracefs/instances/grizzly_composer_retry
    composer_egl_instance=$composer_tracefs/instances/grizzly_composer_egl
    composer_fatal_lib=/grizzly-composer-root/system/lib64/liblog.so
    composer_egl_lib=/grizzly-composer-root/vendor/lib64/libIMGegl.so
    [ "$("$bb" uname -r)" = 6.12.81-android16-6-gf5369e7496cb-ab16467452-4k ] ||
        return 1
    "$bb" awk '$3 == "do_execveat_common" { exec++ }
               $3 == "alloc_bprm" { main++ }
               $3 == "open_exec" { interpreter++ }
               $3 == "security_bprm_creds_for_exec" { creds++ }
               $3 == "selinux_bprm_creds_for_exec" { selinux++ }
               $3 == "security_context_str_to_sid" { parent_context++ }
               $3 == "security_context_to_sid_core" { sid_context++ }
               $3 == "sidtab_context_to_sid" { sidtab_context++ }
               $3 == "__arm64_sys_setns" { setns++ }
               $3 == "switch_task_namespaces" { ns_switch++ }
               $3 == "security_transition_sid_user" { parent_transition++ }
               $3 == "security_transition_sid" { transition++ }
               $3 == "check_nnp_nosuid" { nnp++ }
               $3 == "avc_has_perm" { avc++ }
               $3 == "security_bprm_check" { check++ }
               $3 == "security_bprm_creds_from_file" { file_creds++ }
               $3 == "binder_transaction" { transaction++ }
               $3 == "binder_ioctl_set_ctx_mgr" { manager++ }
               END { exit (transaction != 1 || manager != 1 || exec != 1 || main != 1 || interpreter != 1 ||
                            creds != 1 || selinux != 1 || parent_context != 1 || sid_context != 1 || sidtab_context != 1 || setns != 1 || ns_switch != 1 ||
                            parent_transition != 1 || transition != 1 ||
                            nnp != 1 || avc != 1 || check != 1 || file_creds != 1) }' /proc/kallsyms || return 1
    "$bb" mkdir -m 0700 "$composer_tracefs" &&
        "$bb" mount -t tracefs -o nosuid,nodev,noexec tracefs "$composer_tracefs" || return 1
    if [ -e "$composer_instance" ] || [ -e "$composer_fatal_instance" ] ||
       [ -e "$composer_binder_instance" ] || [ -e "$composer_tracefs/events/grizzly_binder" ] ||
       [ -e "$composer_retry_instance" ] || [ -e "$composer_egl_instance" ] ||
       [ -e "$composer_tracefs/events/grizzly_exec" ] ||
       [ -e "$composer_tracefs/events/grizzly_fatal" ] ||
       [ -e "$composer_tracefs/events/grizzly_egl" ]; then
        "$bb" umount "$composer_tracefs"
        return 1
    fi
    # Stock init chroots into this inner EROFS before starting services. The
    # outer-labels copy is a distinct inode for the pre-chroot exec path.
    # D1's exact ELF maps file offset 0x9c60 at virtual 0x9c60.
    # Filter inside tracefs before any message enters the private ring buffer.
    if ! { [ -f "$composer_fatal_lib" ] && [ ! -L "$composer_fatal_lib" ] &&
           [ "$("$bb" sha256sum < "$composer_fatal_lib")" = '2cda1f4202431f27f7b331ee5505a565263c8e24a093018dd13b5c2ab95bffcd  -' ] &&
           [ -f "$composer_egl_lib" ] && [ ! -L "$composer_egl_lib" ] &&
           [ "$("$bb" sha256sum < "$composer_egl_lib")" = 'b48cb035e7ea2034964a3bce8bfd58ec477f68edc3da1badc3bc89e1ec703a09  -' ] &&
           "$bb" mkdir "$composer_fatal_instance" &&
           printf '0\n' > "$composer_fatal_instance/tracing_on" &&
           printf 'mono\n' > "$composer_fatal_instance/trace_clock" &&
           printf '0\n' > "$composer_fatal_instance/options/overwrite" &&
           printf '256\n' > "$composer_fatal_instance/buffer_size_kb" &&
           printf 'p:grizzly_fatal/fatal_log %s:0x9c60 comm=$comm prio=+12(%%x0):u32 msg=+0(+40(%%x0)):string\n' "$composer_fatal_lib" >> "$composer_tracefs/uprobe_events" &&
           printf '%s\n' 'prio == 7 && (comm == "surfaceflinger" || comm == "RenderEngine")' > "$composer_fatal_instance/events/grizzly_fatal/fatal_log/filter" &&
           printf '1\n' > "$composer_fatal_instance/events/grizzly_fatal/fatal_log/enable" &&
           printf '1\n' > "$composer_fatal_instance/tracing_on" &&
           "$bb" mkdir "$composer_egl_instance" &&
           printf '0\n' > "$composer_egl_instance/tracing_on" &&
           printf 'mono\n' > "$composer_egl_instance/trace_clock" &&
           printf '0\n' > "$composer_egl_instance/options/overwrite" &&
           printf '512\n' > "$composer_egl_instance/buffer_size_kb" &&
           # This exact D1 IMGeglCreateContext null-return site follows
           # TLS_Open and stores the thread's EGL status at [x19]. Reading
           # it here leaves the error state untouched.
           printf 'p:grizzly_egl/context_failure %s:0x3445c comm=$comm err=+0(%%x19):x32\n' "$composer_egl_lib" >> "$composer_tracefs/uprobe_events" &&
           printf '%s\n' 'comm == "RenderEngine"' > "$composer_egl_instance/events/grizzly_egl/context_failure/filter" &&
           printf '1\n' > "$composer_egl_instance/events/grizzly_egl/context_failure/enable" &&
           # At exact D1 offset 0x33628, the vendor parser has just
           # loaded one attribute key into w2 and its value into w21.
           # Capture registers after the load, without dereferencing the
           # caller's attribute pointer or changing EGL error state.
           printf 'p:grizzly_egl/context_attribute %s:0x33628 comm=$comm key=%%x2:x32 val=%%x21:x32\n' "$composer_egl_lib" >> "$composer_tracefs/uprobe_events" &&
           printf '%s\n' 'comm == "RenderEngine"' > "$composer_egl_instance/events/grizzly_egl/context_attribute/filter" &&
           printf '1\n' > "$composer_egl_instance/events/grizzly_egl/context_attribute/enable" &&
           # Record the internal API mode just after its load in the
           # recognized 0x3098 branch. The compare at 0x336f4 may reject
           # modes >= 2 before selecting either requested version.
           printf 'p:grizzly_egl/context_api %s:0x336f4 comm=$comm key=%%x2:x32 mode=%%x3:x32\n' "$composer_egl_lib" >> "$composer_tracefs/uprobe_events" &&
           printf '%s\n' 'comm == "RenderEngine"' > "$composer_egl_instance/events/grizzly_egl/context_api/filter" &&
           printf '1\n' > "$composer_egl_instance/events/grizzly_egl/context_api/enable" &&
           # CFG_GenerateVariant may return an EGL error without a direct
           # 0x3004 assignment in this function. Capture its return value
           # before the caller compares it at 0x33ba0.
           printf 'p:grizzly_egl/variant_result %s:0x33b9c comm=$comm result=%%x0:x32\n' "$composer_egl_lib" >> "$composer_tracefs/uprobe_events" &&
           printf '%s\n' 'comm == "RenderEngine"' > "$composer_egl_instance/events/grizzly_egl/variant_result/filter" &&
           printf '1\n' > "$composer_egl_instance/events/grizzly_egl/variant_result/enable" &&
           stock_composer_bad_attr_arm &&
           printf '%s\n' 'prio >= 5 && prio <= 6 && (comm == "surfaceflinger" || comm == "RenderEngine")' > "$composer_egl_instance/events/grizzly_fatal/fatal_log/filter" &&
           printf '1\n' > "$composer_egl_instance/events/grizzly_fatal/fatal_log/enable" &&
           printf '1\n' > "$composer_egl_instance/tracing_on" &&
           stock_composer_binder_arm &&
           "$bb" mkdir "$composer_instance" &&
           printf '0\n' > "$composer_instance/tracing_on" &&
           printf 'mono\n' > "$composer_instance/trace_clock" &&
           printf '0\n' > "$composer_instance/options/overwrite" &&
           printf '8192\n' > "$composer_instance/buffer_size_kb" &&
           printf '%s\n' 'p:grizzly_exec/enter do_execveat_common filename=+0(+0(%x1)):string' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/exit do_execveat_common result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/main_enter alloc_bprm filename=+0(+0(%x1)):string' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/main_exit alloc_bprm result=$retval:s64' >> "$composer_tracefs/kprobe_events" &&
           # Offsets come from the exact D1 factory Image BTF: binprm.file=64,
           # file.{f_inode,f_path}=40,64, inode.{i_sb,i_ino,i_size}=40,64,80,
           # super_block.{s_dev,s_magic}=16,96, task.nsproxy=2384,
           # nsproxy.mnt_ns=24, ns_common.inum=16. The vfsmount is embedded
           # at mount.mnt=32; mount.{mnt_ns,mnt_id}=272,332, so offsets
           # from file.f_path.mnt are 240 and 300. Keep the optional mount
           # fetch separate from the verified inode fetch. This D1 kernel
           # rejects $current in dynamic fetches.
           printf '%s\n' 'p:grizzly_exec/creds_file security_bprm_creds_for_exec dev=+16(+40(+40(+64(%x0)))):x32 ino=+64(+40(+64(%x0))):u64 magic=+96(+40(+40(+64(%x0)))):x64 size=+80(+40(+64(%x0))):u64' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/creds_mount security_bprm_creds_for_exec id=+300(+64(+64(%x0))):u32 ns=+16(+240(+64(+64(%x0)))):u32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/creds_result security_bprm_creds_for_exec result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/selinux_result selinux_bprm_creds_for_exec result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/parent_context security_context_str_to_sid context=+0(%x0):string' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/sid_context security_context_to_sid_core context=+0($arg1):string sid=+0($arg3):u32 result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/sidtab_context sidtab_context_to_sid user=+0($arg2):u32 role=+4($arg2):u32 type=+8($arg2):u32 len=+12($arg2):u32 sid=+0($arg3):u32 result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/setns_enter __arm64_sys_setns fd=+0($arg1):u32 nstype=+8($arg1):u32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/ns_switch_seen switch_task_namespaces' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/ns_switch switch_task_namespaces before=+16(+24(+2384(%x0))):u32 after=+16(+24(%x1)):u32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/setns_result __arm64_sys_setns result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/parent_transition security_transition_sid_user ssid=%x0:x32 tsid=%x1:x32 tclass=%x2:x16' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/kernel_transition security_transition_sid ssid=%x0:x32 tsid=%x1:x32 tclass=%x2:x16' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/transition_result security_transition_sid result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/nnp_result check_nnp_nosuid result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/avc_args avc_has_perm ssid=%x0:x32 tsid=%x1:x32 tclass=%x2:x16 requested=%x3:x32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/avc_result avc_has_perm result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/check_result security_bprm_check result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/file_creds_result security_bprm_creds_from_file result=$retval:s32' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'p:grizzly_exec/interpreter_enter open_exec filename=+0(%x0):string' >> "$composer_tracefs/kprobe_events" &&
           printf '%s\n' 'r32:grizzly_exec/interpreter_exit open_exec result=$retval:s64' >> "$composer_tracefs/kprobe_events" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/enter/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/exit/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/main_enter/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/main_exit/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/creds_file/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/creds_mount/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/creds_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/selinux_result/enable" &&
           printf '%s\n' 'common_pid == 1' > "$composer_instance/events/grizzly_exec/parent_context/filter" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/parent_context/enable" &&
           printf '%s\n' 'sid == 29 && result == 0' > "$composer_instance/events/grizzly_exec/sid_context/filter" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/sid_context/enable" &&
           printf '%s\n' 'result == 0 && (sid == 29 || sid == 618)' > "$composer_instance/events/grizzly_exec/sidtab_context/filter" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/sidtab_context/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/setns_enter/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/ns_switch_seen/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/ns_switch/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/setns_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/parent_transition/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/kernel_transition/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/transition_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/nnp_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/avc_args/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/avc_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/check_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/file_creds_result/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/interpreter_enter/enable" &&
           printf '1\n' > "$composer_instance/events/grizzly_exec/interpreter_exit/enable" &&
           printf '1\n' > "$composer_instance/tracing_on"; }; then
        stock_composer_trace_cleanup
        return 1
    fi
    stock_inventory_log 'Composer init exec trace and separate exact D1 Binder, display fatal and EGL error-site buffers armed before stock init'
}

stock_composer_trace_start() {
    composer_trace_arm_deadline=41
    composer_trace_export_deadline=42
    if [ -f /grizzly-inventory/ram-composer-late-usb ] &&
       [ ! -L /grizzly-inventory/ram-composer-late-usb ]; then
        composer_trace_arm_deadline=49
        composer_trace_export_deadline=50
    fi
    set -- start
    if command -v stock_frame_arm >/dev/null; then
        stock_frame_arm || return 1
        set -- start "$composer_display_irq"
    fi
    stock_composer_check_time "$composer_trace_arm_deadline" &&
        /grizzly-composer/trace-collector "$@" || return 1
    stock_inventory_log "Composer init exec trace collector armed for ${composer_trace_export_deadline}-second export"
}

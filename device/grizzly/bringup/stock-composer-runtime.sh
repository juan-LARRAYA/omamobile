# SPDX-License-Identifier: MIT
# shellcheck shell=sh
# shellcheck disable=SC2016,SC2034,SC2100,SC2154

composer_home=/grizzly-composer
composer_root=/grizzly-composer-root
composer_inventory=/grizzly-inventory
composer_runtime=$composer_home/runtime
composer_manifest=$composer_home/display.modules
composer_guard=$composer_inventory/nv-verified

stock_composer_fail() {
    stock_inventory_log "Composer startup refused at step=$1"
    return 1
}

stock_composer_timer_arm() {
    [ -x "$composer_runtime" ] && [ ! -L "$composer_runtime" ] &&
        [ ! -e "$composer_home/.timer-armed" ] && [ ! -L "$composer_home/.timer-armed" ] ||
        return 1
    "$composer_runtime" return &
    composer_timer=$!
    for _composer_try in 1 2 3; do
        if stock_composer_timer_alive; then
            if [ -f /grizzly-inventory/ram-composer-exec-trace ] &&
               [ ! -L /grizzly-inventory/ram-composer-exec-trace ]; then
                if [ -f /grizzly-inventory/ram-composer-late-usb ] &&
                   [ ! -L /grizzly-inventory/ram-composer-late-usb ]; then
                    stock_inventory_log 'Composer independent warm return armed deadline_s=120'
                else
                    stock_inventory_log 'Composer independent warm return armed deadline_s=50'
                fi
            else
                stock_inventory_log 'Composer independent warm return armed deadline_s=90'
            fi
            return 0
        fi
        "$bb" sleep 1 || break
    done
    "$bb" kill -KILL "$composer_timer" 2>/dev/null || :
    wait "$composer_timer" 2>/dev/null || :
    return 1
}

stock_composer_timer_alive() {
    [ -f "$composer_home/.timer-armed" ] && [ ! -L "$composer_home/.timer-armed" ] &&
        "$bb" kill -0 "$composer_timer"
}

stock_composer_check_time() {
    stock_composer_timer_alive &&
        IFS=' ' read -r composer_uptime _ < /proc/uptime &&
        [ "${composer_uptime%%.*}" -lt "$1" ]
}

stock_composer_guard_recheck() {
    [ -f "$composer_guard" ] && [ ! -L "$composer_guard" ] &&
        stock_nv_guard "$bb" /sys/class/block /proc/self/mountinfo "$composer_inventory/composer-nv-recheck"
}

stock_composer_i2c_check() (
    set +f
    panel=/sys/bus/platform/drivers/i2c_designware
    [ -L "$panel/3a1ce000.i2c" ] && [ -L "$panel/3a1cd000.i2c" ] || return 1
    for entry in "$panel"/*; do
        [ -L "$entry" ] || continue
        case ${entry##*/} in 3a1ce000.i2c|3a1cd000.i2c|module) ;; *) return 1 ;; esac
    done
)

stock_composer_payload() (
    stage=$composer_home/payload
    name=part-01.tar.zst
    meta=$composer_home/payload.sha256
    size=$composer_home/payload.bytes
    decode=$composer_home/zstd
    for path in "$stage/$name" "$meta" "$size" "$decode"; do
        [ -f "$path" ] && [ ! -L "$path" ] || return 1
    done
    [ -x "$decode" ] && [ "$( "$bb" readlink -f "$stage" )" = "$stage" ] || return 1
    IFS=' ' read -r hash recorded more < "$meta" &&
        [ "${#hash}" -eq 64 ] && [ "$recorded" = "$name" ] && [ -z "$more" ] || return 1
    case $hash in *[!0-9a-f]*) return 1 ;; esac
    IFS= read -r bytes < "$size" || return 1
    case $bytes in ''|*[!0-9]*) return 1 ;; esac
    [ "${#bytes}" -le 9 ] && [ "$bytes" -gt 0 ] && [ "$bytes" -le 150000000 ] &&
        [ "$( "$bb" stat -c %s "$stage/$name" )" = "$bytes" ] || return 1
    [ "$( "$bb" sha256sum < "$stage/$name" )" = "$hash  -" ] || return 1
    # Factory SELinux permits init's early policy files on rootfs, before restorecon.
    # shellcheck disable=SC2016
    "$bb" awk '$5 == "/" {
        if ($6 !~ /^rw(,|$)/) bad++;
        for (i=7; i<=NF; i++) {
            if ($i == "-") { if ($(i+1) == "rootfs") ok++; break; }
            if ($i ~ /^(shared|master):/) bad++;
        }
    } END { exit (ok != 1 || bad) }' /proc/self/mountinfo &&
        "$bb" awk '$1 == "MemAvailable:" && $2 >= 2097152 { ok++ }
                   END { exit (ok != 1) }' /proc/meminfo &&
        "$bb" mkdir -m 0755 "$composer_root" || return 1
    # Android second-stage init changes propagation on / itself. A chroot
    # into an ordinary rootfs directory is not a mount root, so that call
    # returns EINVAL. Bind the empty RAM root to itself before any children
    # are mounted, so later system/APEX/dev mounts remain visible beneath it.
    [ ! -L "$composer_root" ] &&
        [ -z "$("$bb" ls -A "$composer_root")" ] &&
        "$bb" awk -v target="$composer_root" '$5 == target { count++ }
                   END { exit (count != 0) }' /proc/self/mountinfo &&
        "$bb" mount --bind "$composer_root" "$composer_root" &&
        "$bb" awk -v target="$composer_root" '$5 == target {
            count++; if ($6 !~ /^rw(,|$)/) bad++;
            for (i=7; i<=NF; i++) if ($i == "-") {
                if ($(i+1) == "rootfs") rootfs++;
                break;
            }
        } END { exit (count != 1 || bad || rootfs != 1) }' \
            /proc/self/mountinfo || return 1
    stock_inventory_log 'Composer RAM root is a mountpoint before child mounts'
    bundle=$composer_root/.payload.tar
    images=$composer_root/.parts
    # Decode and extract separately so a decoder error cannot be masked by tar.
    "$decode" -dc "$stage/$name" > "$bundle" || return 1
    entries=$("$bb" tar -tf "$bundle") || return 1
    expected=$(printf '%s\n' product.erofs system.erofs system_ext.erofs vendor.erofs)
    if [ -f /grizzly-inventory/ram-composer-outer-labels ] &&
       [ ! -L /grizzly-inventory/ram-composer-outer-labels ]; then
        expected=$(printf '%s\n' "$expected" outer_labels.erofs)
    fi
    [ "$entries" = "$expected" ] && "$bb" mkdir -m 0700 "$images" &&
        "$bb" tar -xf "$bundle" -C "$images" &&
        "$bb" rm -f "$bundle" "$stage/$name" || return 1
    for part in system system_ext product vendor; do
        [ -f "$images/$part.erofs" ] && [ ! -L "$images/$part.erofs" ] &&
            [ "$("$bb" stat -c %s "$images/$part.erofs")" -gt 4096 ] &&
            "$bb" chmod 0400 "$images/$part.erofs" || return 1
    done
    if [ -f /grizzly-inventory/ram-composer-outer-labels ] &&
       [ ! -L /grizzly-inventory/ram-composer-outer-labels ]; then
        [ -f "$images/outer_labels.erofs" ] &&
            [ ! -L "$images/outer_labels.erofs" ] &&
            [ "$("$bb" stat -c %s "$images/outer_labels.erofs")" -ge 4096 ] &&
            "$bb" chmod 0400 "$images/outer_labels.erofs" || return 1
    fi
    for tree in system vendor product system_ext apex dev proc sys data metadata linkerconfig mnt; do
        [ ! -L "$composer_root/$tree" ] && "$bb" mkdir -p "$composer_root/$tree" || return 1
    done
    [ ! -e "$composer_root/etc" ] && [ ! -L "$composer_root/etc" ] &&
        "$bb" ln -s /system/etc "$composer_root/etc" &&
        [ "$("$bb" readlink "$composer_root/etc")" = /system/etc ] || return 1
    [ ! -e "$composer_root/odm" ] && [ ! -L "$composer_root/odm" ] &&
        "$bb" mkdir -m 0755 "$composer_root/odm" &&
        "$bb" ln -s /vendor/odm/etc "$composer_root/odm/etc" || return 1
    stock_inventory_log 'Composer labeled EROFS archive length and SHA-256 verified'
)

stock_composer_loop_minor() (
    sys=$1
    loop=$2
    block=$sys/class/block/loop$loop
    IFS= read -r device < "$block/dev" || return 1
    case $device in 7:*) ;; *) return 1 ;; esac
    minor=${device#7:}
    case $minor in ''|*[!0-9]*) return 1 ;; esac
    [ -L "$sys/dev/block/$device" ] &&
        target=$("$bb" readlink -f "$block") && [ -n "$target" ] &&
        [ "$("$bb" readlink -f "$sys/dev/block/$device")" = "$target" ] || return 1
    printf '%s\n' "$minor"
)

# The stock partition labels are stored as EROFS security xattrs. Rootfs
# copies cannot be relabeled after the exact D1 policy becomes enforcing.
# Mount the four RAM images before entering stock init. In particular, system
# must not be nosuid: stock init re-executes across a SELinux domain boundary.
stock_composer_partition() (
    part=$1
    loop=$2
    image=$composer_root/.parts/$part.erofs
    target=$composer_root/$part
    loopnode=$composer_home/loop-$loop
    block=/sys/class/block/loop$loop
    case $part:$loop in system:2|system_ext:3|product:4|vendor:5) ;; *) return 1 ;; esac
    [ -f "$image" ] && [ ! -L "$image" ] &&
        [ -d "$target" ] && [ ! -L "$target" ] &&
        [ -z "$("$bb" ls -A "$target")" ] &&
        [ ! -e "$loopnode" ] && [ ! -L "$loopnode" ] &&
        [ ! -e "$block/loop/backing_file" ] || return 1
    minor=$(stock_composer_loop_minor /sys "$loop") || return 1
    "$bb" mknod -m 0600 "$loopnode" b 7 "$minor" &&
        "$bb" losetup -r "$loopnode" "$image" &&
        [ "$("$bb" cat "$block/ro")" = 1 ] &&
        [ "$("$bb" cat "$block/loop/backing_file")" = "$image" ] &&
        "$bb" mount -t erofs -o ro,nodev "$loopnode" "$target" || return 1
    # Check both the block read-only bit and the mounted filesystem state.
    # shellcheck disable=SC2016
    "$bb" awk -v target="$target" '$5 == target {
        count++; if ($6 !~ /^ro(,|$)/) bad++;
        for (i=7; i<=NF; i++) if ($i == "-") {
            if ($(i+1) == "erofs") erofs++;
            break;
        }
    } END { exit (count != 1 || bad || erofs != 1) }' /proc/self/mountinfo || return 1
    stock_inventory_log "Composer labeled partition ready part=$part loop=$loop ro=1"
)

stock_composer_partitions() {
    stock_composer_partition system 2 &&
        stock_composer_partition system_ext 3 &&
        stock_composer_partition product 4 &&
        stock_composer_partition vendor 5 &&
        [ -x "$composer_root/system/bin/init" ] &&
        [ -f "$composer_root/system/etc/init/hw/init.rc" ] &&
        [ -f "$composer_root/system/etc/grizzly-composer/apex-root/apex-info-list.xml" ] &&
        [ -d "$composer_root/system/etc/grizzly-composer/apex-root/com.android.runtime" ] &&
        [ -d "$composer_root/system/etc/grizzly-composer/apex-root/com.android.i18n" ] &&
        [ "$("$bb" readlink "$composer_root/system/etc/grizzly-composer/apex-root/com.android.runtime@1")" = \
            /apex/com.android.runtime ] &&
        [ "$("$bb" readlink "$composer_root/system/etc/grizzly-composer/apex-root/com.android.i18n@1")" = \
            /apex/com.android.i18n ] &&
        [ -f "$composer_root/system/etc/grizzly-composer/linkerconfig-root/ld.config.txt" ] &&
        [ "$("$bb" sha256sum < "$composer_root/system/etc/grizzly-composer/linkerconfig-root/ld.config.txt")" = \
          "$("$bb" sha256sum < "$composer_root/system/etc/grizzly-composer/ld.config.txt")" ]
}

stock_composer_subcontext_path() {
    stock_composer_guard_recheck &&
        [ -x "$composer_root/system/bin/init" ] &&
        "$composer_runtime" subcontext-path || return 1
    stock_inventory_log 'Composer RAM chroot resolves the stock init subcontext path to the same read-only ELF'
}

# Stock first-stage init mounts /mnt as tmpfs before second-stage namespace
# setup. Keep the read-only APEX loop mounts beneath the same private tmpfs;
# mounting it later would hide their source paths.
stock_composer_mnt() (
    target=$composer_root/mnt
    [ -d "$target" ] && [ ! -L "$target" ] &&
        [ -z "$("$bb" ls -A "$target")" ] &&
        "$bb" mount -t tmpfs -o nosuid,nodev,noexec,mode=0755,uid=0,gid=1000,size=16m \
            tmpfs "$target" &&
        [ "$("$bb" stat -c %d "$target")" != "$("$bb" stat -c %d "$composer_root")" ] &&
        [ "$("$bb" stat -c %g "$target")" = 1000 ] &&
        "$bb" mkdir -m 0755 -p "$target/grizzly-composer/apex" || return 1
    stock_inventory_log 'Composer private /mnt tmpfs ready before APEX mounts'
)

# Keep the read-only APEX sources under /mnt. Stock second-stage init
# overmounts /apex, so restricted early-init binds each child afterward.
stock_composer_apex() (
    id=$1
    loop=$2
    img=$composer_root/.$id.apex.img
    loopnode=$composer_home/loop-$loop
    archive=$composer_root/system/apex/$id.apex
    target=$composer_root/mnt/grizzly-composer/apex/$id
    block=/sys/class/block/loop$loop
    apex_fail() {
        stock_inventory_log "Composer APEX refused id=$id loop=$loop step=$1"
        return 1
    }
    [ -f "$archive" ] && [ ! -L "$archive" ] && [ ! -e "$target" ] && [ ! -L "$target" ] &&
        [ ! -e "$loopnode" ] && [ ! -L "$loopnode" ] &&
        [ ! -e "$block/loop/backing_file" ] || { apex_fail preflight; return 1; }
    minor=$(stock_composer_loop_minor /sys "$loop") || { apex_fail device-number; return 1; }
    { "$bb" unzip -p "$archive" apex_payload.img > "$img" && [ -s "$img" ] &&
        "$bb" chmod 0400 "$img" && "$bb" mkdir -p "$target"; } ||
        { apex_fail extract; return 1; }
    { "$bb" mknod -m 0600 "$loopnode" b 7 "$minor" &&
        "$bb" losetup -r "$loopnode" "$img"; } || { apex_fail attach; return 1; }
    [ "$( "$bb" cat "$block/ro" )" = 1 ] &&
        [ "$( "$bb" cat "$block/loop/backing_file" )" = "$img" ] ||
        { apex_fail readback; return 1; }
    "$bb" mount -t erofs -o ro,nosuid,nodev "$loopnode" "$target" ||
        { apex_fail mount; return 1; }
    stock_inventory_log "Composer APEX ready id=$id loop=$loop minor=$minor ro=1"
)

# The stock dynamic linker runs before init's early-init actions. Give it the
# same labeled, read-only APEX and linkerconfig views that early-init later
# restores after stock init overmounts /apex and /linkerconfig with tmpfs.
stock_composer_bind_view() (
    source=$1
    target=$2
    [ -d "$source" ] && [ ! -L "$source" ] &&
        [ -d "$target" ] && [ ! -L "$target" ] &&
        [ -z "$("$bb" ls -A "$target")" ] &&
        "$bb" mount --bind "$source" "$target" &&
        [ "$("$bb" stat -c '%d:%i' "$source")" = \
          "$("$bb" stat -c '%d:%i' "$target")" ] || return 1
    # The binding must retain its EROFS read-only superblock and must be the
    # only mount at this destination before stock init takes over.
    # shellcheck disable=SC2016
    "$bb" awk -v target="$target" '$5 == target {
        count++; if ($6 !~ /^ro(,|$)/) bad++;
        for (i=7; i<=NF; i++) if ($i == "-") {
            if ($(i+1) == "erofs") erofs++;
            break;
        }
    } END { exit (count != 1 || bad || erofs != 1) }' /proc/self/mountinfo
)

stock_composer_linker_views() {
    stock_composer_bind_view \
        "$composer_root/system/etc/grizzly-composer/apex-root" \
        "$composer_root/apex" &&
        stock_composer_bind_view \
            "$composer_root/mnt/grizzly-composer/apex/com.android.runtime" \
            "$composer_root/apex/com.android.runtime" &&
        stock_composer_bind_view \
            "$composer_root/mnt/grizzly-composer/apex/com.android.i18n" \
            "$composer_root/apex/com.android.i18n" &&
        stock_composer_bind_view \
            "$composer_root/system/etc/grizzly-composer/linkerconfig-root" \
            "$composer_root/linkerconfig" &&
        [ -f "$composer_root/apex/com.android.runtime/lib64/bionic/libc.so" ] &&
        [ -f "$composer_root/linkerconfig/ld.config.txt" ] &&
        [ "$("$bb" sha256sum < "$composer_root/linkerconfig/ld.config.txt")" = \
          "$("$bb" sha256sum < "$composer_root/system/etc/grizzly-composer/ld.config.txt")" ] ||
        return 1
    stock_inventory_log 'Composer read-only APEX and linkerconfig views ready before stock init'
}

# Stock init and early servicemanager both use this bootstrap interpreter.
# The labeled system EROFS now contains the exact D1 bootstrap linker, so
# verify it in place instead of replacing it with the Runtime APEX linker.
stock_composer_bootstrap_linker() (
    target=$composer_root/system/bin/bootstrap/linker64
    target_hash=18b5e2a6b6eb0cdb63cf95e446529469efc726266054b1e0fb77961906e79930
    if [ ! -f "$target" ] || [ -L "$target" ]; then
        stock_inventory_log 'Composer bootstrap linker guard refused step=file'
        return 1
    fi
    if [ "$("$bb" sha256sum < "$target")" != "$target_hash  -" ]; then
        stock_inventory_log 'Composer bootstrap linker guard refused step=hash'
        return 1
    fi
    if "$composer_runtime" bootstrap-linker; then
        :
    else
        guard_result=$?
        stock_inventory_log "Composer bootstrap linker guard refused step=metadata code=$guard_result"
        return 1
    fi
    if ! "$bb" awk -v system_mount="$composer_root/system" -v linker="$target" '
            $5 == system_mount {
                system_count++
                split($6, flags, ",")
                for (i in flags) {
                    if (flags[i] == "ro") ro++
                    if (flags[i] == "nosuid" || flags[i] == "noexec") bad++
                }
                for (i=7; i<=NF; i++) if ($i == "-") {
                    if ($(i+1) == "erofs") erofs++
                    break
                }
            }
            $5 == linker { linker_mounts++ }
            END { exit (system_count != 1 || ro != 1 || erofs != 1 || bad || linker_mounts) }
        ' /proc/self/mountinfo; then
        stock_inventory_log 'Composer bootstrap linker guard refused step=mount'
        return 1
    fi
    stock_inventory_log 'Composer exact stock bootstrap linker retained with verified label and executable EROFS mount'
)

# Diagnostic only: a failed subcontext exec opens the init ELF but returns
# ENOENT on its absolute interpreter path. If its root is unexpectedly still
# the outer RAM initramfs, provide just that interpreter there. A successful
# open would support that root hypothesis; it would not prove Android started.
stock_composer_outer_linker() (
    marker=/grizzly-inventory/ram-composer-outer-linker
    if [ ! -e "$marker" ] && [ ! -L "$marker" ]; then
        return 0
    fi
    source=$composer_root/system/bin/bootstrap/linker64
    outer=/system/bin/bootstrap/linker64
    [ -f "$marker" ] && [ ! -L "$marker" ] &&
        [ -d /system ] && [ ! -L /system ] &&
        [ -d /system/bin ] && [ ! -L /system/bin ] &&
        [ "$("$bb" stat -c %d /)" = "$("$bb" stat -c %d /system)" ] &&
        [ "$("$bb" stat -c %d /)" = "$("$bb" stat -c %d /system/bin)" ] &&
        [ ! -e /system/bin/bootstrap ] && [ ! -L /system/bin/bootstrap ] &&
        [ -f "$source" ] && [ ! -L "$source" ] &&
        "$bb" mkdir -m 0755 /system/bin/bootstrap &&
        "$bb" ln -s "$source" "$outer" &&
        [ "$("$bb" readlink "$outer")" = "$source" ] &&
        [ "$("$bb" stat -L -c '%d:%i' "$outer")" = \
          "$("$bb" stat -c '%d:%i' "$source")" ] || return 1
    stock_inventory_log 'Composer diagnostic outer interpreter alias ready'
)

# Only in the outer-label fixture: bind exact D1 bytes from labeled,
# read-only EROFS sources over the outer RAM-root objects seen in the
# vendor_init AVCs. The stock init's current /system view is untouched.
stock_composer_outer_labels() (
    marker=/grizzly-inventory/ram-composer-outer-labels
    pvr_marker=/grizzly-inventory/ram-composer-pvr-labels
    dual_marker=/grizzly-inventory/ram-composer-pvr-dual-labels
    if [ ! -e "$marker" ] && [ ! -L "$marker" ]; then
        return 0
    fi
    image=$composer_root/.parts/outer_labels.erofs
    target=$composer_root/.outer-labels
    loopnode=$composer_home/loop-6
    block=/sys/class/block/loop6
    [ -f "$marker" ] && [ ! -L "$marker" ] &&
        [ -f /grizzly-inventory/ram-composer-dri-labels ] &&
        [ ! -L /grizzly-inventory/ram-composer-dri-labels ] &&
        [ -f /grizzly-inventory/ram-composer-outer-linker ] &&
        [ ! -L /grizzly-inventory/ram-composer-outer-linker ] &&
        [ -f "$composer_guard" ] && [ ! -L "$composer_guard" ] &&
        [ -f "$image" ] && [ ! -L "$image" ] &&
        [ ! -e "$target" ] && [ ! -L "$target" ] &&
        [ ! -e "$loopnode" ] && [ ! -L "$loopnode" ] &&
        [ ! -e "$block/loop/backing_file" ] &&
        stock_composer_guard_recheck || return 1
    minor=$(stock_composer_loop_minor /sys 6) || return 1
    "$bb" mkdir -m 0555 "$target" &&
        "$bb" mknod -m 0600 "$loopnode" b 7 "$minor" &&
        "$bb" losetup -r "$loopnode" "$image" &&
        [ "$("$bb" cat "$block/ro")" = 1 ] &&
        [ "$("$bb" cat "$block/loop/backing_file")" = "$image" ] &&
        "$bb" mount -t erofs -o ro,nosuid "$loopnode" "$target" || return 1
    # shellcheck disable=SC2016
    "$bb" awk -v target="$target" '$5 == target {
        count++; if ($6 !~ /^ro(,|$)/ || $6 ~ /(^|,)(noexec|nodev)(,|$)/) bad++;
        for (i=7; i<=NF; i++) if ($i == "-") {
            if ($(i+1) == "erofs") erofs++;
            break;
        }
    } END { exit (count != 1 || bad || erofs != 1) }' /proc/self/mountinfo || return 1
    [ -z "$("$bb" find "$target" -type b -print)" ] || return 1
    char_nodes=$("$bb" find "$target" -type c -print | "$bb" sort) || return 1
    expected_nodes=$(printf '%s\n' "$target/dri/card0" "$target/dri/renderD128")
    if [ -e "$pvr_marker" ] || [ -L "$pvr_marker" ]; then
        [ -f "$pvr_marker" ] && [ ! -L "$pvr_marker" ] || return 1
        expected_nodes=$(printf '%s\n' "$target/dri/card0" "$target/dri/renderD128" "$target/pvr_sync")
    fi
    if [ -e "$dual_marker" ] || [ -L "$dual_marker" ]; then
        [ -f "$dual_marker" ] && [ ! -L "$dual_marker" ] &&
            [ -f "$pvr_marker" ] && [ ! -L "$pvr_marker" ] || return 1
        expected_nodes=$(printf '%s\n' "$target/dri/card0" "$target/dri/renderD128" "$target/pvr_sync" "$target/pvr_sync-266")
    fi
    [ "$char_nodes" = "$expected_nodes" ] || return 1
    for pair in \
        "$target/linkerconfig/ld.config.txt:/linkerconfig/ld.config.txt:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" \
        "$target/system/etc/ld.config.txt:/system/etc/ld.config.txt:850e6c29e68eec2ca97850084052fe8b379f23406b96dec8187edef7dd595421" \
        "$target/system/lib64/ld-android.so:/system/lib64/ld-android.so:fb85e43c6c60c92fa625d69fd42168140452105d86573504ec34b7c88dbb7556" \
        "$target/system/lib64/libbase.so:/system/lib64/libbase.so:8c95f9e5144636eac55491ae3179271bf52ef9ef3b1fff9655bfee8a2b370ce1" \
        "$target/system/lib64/libc++.so:/system/lib64/libc++.so:c2b72fa9b5c3dd375e331439ce78276836a758a942632f27d766533365fd6f8f" \
        "$target/system/lib64/libc.so:/system/lib64/libc.so:19d6da1dd52cd81d1decb6885f79844af3c072c3ca804a400f3e767c9ba89531" \
        "$target/system/lib64/libcrypto.so:/system/lib64/libcrypto.so:3be967725487e40e65314300de9cd46985c145cb62e09d356722e8ce1b9ea513" \
        "$target/system/lib64/libcrypto_utils.so:/system/lib64/libcrypto_utils.so:b044b1564d5b4c0e66fef703ee629687c204844e5103c918741a50e63fbccf91" \
        "$target/system/lib64/libcutils.so:/system/lib64/libcutils.so:d7e4b6753e20aa3d345324678dfda4f8523197aeaec18ffb1f7652ecf6688acd" \
        "$target/system/lib64/libdl.so:/system/lib64/libdl.so:567e0908484de6c49e75e893f2629fcc505920a51bcc0396efe8247d54f4eaf6" \
        "$target/system/lib64/libext2_uuid.so:/system/lib64/libext2_uuid.so:871d6fdfe8eb35f25d8f33ef17dbf9892e41be02c19a90e7608d7acec3f96440" \
        "$target/system/lib64/libext4_utils.so:/system/lib64/libext4_utils.so:c200b22e6947a307e4ef09ca4f4f1c8604d0e1a5fbf27d521795b653f955bb34" \
        "$target/system/lib64/libfec.so:/system/lib64/libfec.so:ac134770fe099c93677a295548820bbc591738f407d7f2c194cc6a80c4b2467e" \
        "$target/system/lib64/libfec_rs.so:/system/lib64/libfec_rs.so:dfe0ecae63fdf77d73e35de9a5e4af41b8f41300eb3892a6f7cb15ac9b6beb0a" \
        "$target/system/lib64/libfs_mgr.so:/system/lib64/libfs_mgr.so:86ad2e4e6b9d2a9bef0b37b8c396213a0a1c3c734bfa91624eec03ede31a10b5" \
        "$target/system/lib64/libgsi.so:/system/lib64/libgsi.so:1761d0e8dd9f2fb4bd2a81bebe02d4561ba7a5ef6e55b7d2667980a4a45377f1" \
        "$target/system/lib64/libjsoncpp.so:/system/lib64/libjsoncpp.so:8e6e6ccf2988e094dbc22948e1b80da7751a034c53a183f1dbdf2b84154014fa" \
        "$target/system/lib64/liblog.so:/system/lib64/liblog.so:2cda1f4202431f27f7b331ee5505a565263c8e24a093018dd13b5c2ab95bffcd" \
        "$target/system/lib64/liblogwrap.so:/system/lib64/liblogwrap.so:fb2731343d1f19bd6a10aab73b091dd0723bf9082623a963ca4755d74fa58c44" \
        "$target/system/lib64/liblp.so:/system/lib64/liblp.so:2fe2ed2f7ab78c825ccbcd57e6350e52d8c326c3f0209b087b88d7402e9615a6" \
        "$target/system/lib64/liblzma.so:/system/lib64/liblzma.so:79d9b3d126fb5121a0e19600bd813fcc42406635827a9fa7f9231507494b30bb" \
        "$target/system/lib64/libm.so:/system/lib64/libm.so:df9bc3c86d1f989ae299707e68eb21eab6413450513a1bc7de2ee42e84195b62" \
        "$target/system/lib64/libpackagelistparser.so:/system/lib64/libpackagelistparser.so:5ad42ba4cad8767a0f52d0650033247ed8d65acd9172928d46c30727184a8b34" \
        "$target/system/lib64/libpcre2.so:/system/lib64/libpcre2.so:8463fcda18b203b15b81678a7e264098134994b3679e411b362ffca7adb9a58a" \
        "$target/system/lib64/libprocessgroup.so:/system/lib64/libprocessgroup.so:74fd70a7e08af123607418ef252b2cdaf2e33c839a8b22516c4c88c88e454c66" \
        "$target/system/lib64/libprocessgroup_setup.so:/system/lib64/libprocessgroup_setup.so:3d2e67c2270215b1bf8ce41862375331aae49a971e442bd389a33aa0c1664876" \
        "$target/system/lib64/libselinux.so:/system/lib64/libselinux.so:8cba4443d470ce15051fe789a372e5c4a9c1cf6ad2cab7d433fa0ea9fbb6f86c" \
        "$target/system/lib64/libsparse.so:/system/lib64/libsparse.so:f684c0cc5fd8e2ef752f1a5a7daca9f12d1f913cdf6d99ad779ace3a6f1e07d4" \
        "$target/system/lib64/libunwindstack.so:/system/lib64/libunwindstack.so:e09e248d5792cebd3543ad029478dc45888ab11ff70b180f9321b847eed7656c" \
        "$target/system/lib64/libutils.so:/system/lib64/libutils.so:88eb13c184bc540a6cfc6f9b0e465c807e2979b4fc9a806d7c66c7a8848d8ba7" \
        "$target/system/lib64/libvendorsupport.so:/system/lib64/libvendorsupport.so:db7e98e4febdb080c81897919747244c7bb454ab3d3c9cdc8646c840c05ed06d" \
        "$target/system/lib64/libz.so:/system/lib64/libz.so:a54031329f29b5dc5ddfeee68a39686856bd2252ab09c73d4d06863e2722c6e0"; do
        source=${pair%%:*}
        remainder=${pair#*:}
        destination=${remainder%%:*}
        expected_hash=${remainder##*:}
        [ -f "$source" ] && [ ! -L "$source" ] &&
            [ -f "$destination" ] && [ ! -L "$destination" ] &&
            [ "$("$bb" stat -c %d "$destination")" = "$("$bb" stat -c %d /)" ] &&
            [ "$("$bb" sha256sum < "$source")" = "$expected_hash  -" ] &&
            [ "$("$bb" sha256sum < "$destination")" = "$expected_hash  -" ] || {
                stock_inventory_log "Composer outer source/hash check failed: $destination"
                return 1
            }
    done
    "$composer_runtime" outer-label-sources || {
        stock_inventory_log 'Composer outer source label check failed'
        return 1
    }
    for pair in \
        "$target/linkerconfig/ld.config.txt:/linkerconfig/ld.config.txt" \
        "$target/system/etc/ld.config.txt:/system/etc/ld.config.txt" \
        "$target/system/lib64/ld-android.so:/system/lib64/ld-android.so" \
        "$target/system/lib64/libbase.so:/system/lib64/libbase.so" \
        "$target/system/lib64/libc++.so:/system/lib64/libc++.so" \
        "$target/system/lib64/libc.so:/system/lib64/libc.so" \
        "$target/system/lib64/libcrypto.so:/system/lib64/libcrypto.so" \
        "$target/system/lib64/libcrypto_utils.so:/system/lib64/libcrypto_utils.so" \
        "$target/system/lib64/libcutils.so:/system/lib64/libcutils.so" \
        "$target/system/lib64/libdl.so:/system/lib64/libdl.so" \
        "$target/system/lib64/libext2_uuid.so:/system/lib64/libext2_uuid.so" \
        "$target/system/lib64/libext4_utils.so:/system/lib64/libext4_utils.so" \
        "$target/system/lib64/libfec.so:/system/lib64/libfec.so" \
        "$target/system/lib64/libfec_rs.so:/system/lib64/libfec_rs.so" \
        "$target/system/lib64/libfs_mgr.so:/system/lib64/libfs_mgr.so" \
        "$target/system/lib64/libgsi.so:/system/lib64/libgsi.so" \
        "$target/system/lib64/libjsoncpp.so:/system/lib64/libjsoncpp.so" \
        "$target/system/lib64/liblog.so:/system/lib64/liblog.so" \
        "$target/system/lib64/liblogwrap.so:/system/lib64/liblogwrap.so" \
        "$target/system/lib64/liblp.so:/system/lib64/liblp.so" \
        "$target/system/lib64/liblzma.so:/system/lib64/liblzma.so" \
        "$target/system/lib64/libm.so:/system/lib64/libm.so" \
        "$target/system/lib64/libpackagelistparser.so:/system/lib64/libpackagelistparser.so" \
        "$target/system/lib64/libpcre2.so:/system/lib64/libpcre2.so" \
        "$target/system/lib64/libprocessgroup.so:/system/lib64/libprocessgroup.so" \
        "$target/system/lib64/libprocessgroup_setup.so:/system/lib64/libprocessgroup_setup.so" \
        "$target/system/lib64/libselinux.so:/system/lib64/libselinux.so" \
        "$target/system/lib64/libsparse.so:/system/lib64/libsparse.so" \
        "$target/system/lib64/libunwindstack.so:/system/lib64/libunwindstack.so" \
        "$target/system/lib64/libutils.so:/system/lib64/libutils.so" \
        "$target/system/lib64/libvendorsupport.so:/system/lib64/libvendorsupport.so" \
        "$target/system/lib64/libz.so:/system/lib64/libz.so"; do
        source=${pair%%:*}
        destination=${pair#*:}
        "$bb" mount --bind "$source" "$destination" &&
            [ "$("$bb" stat -c '%d:%i' "$source")" = \
                "$("$bb" stat -c '%d:%i' "$destination")" ] || {
                    stock_inventory_log "Composer outer bind failed: $destination"
                    return 1
                }
        # shellcheck disable=SC2016
        "$bb" awk -v target="$destination" '$5 == target {
            count++; if ($6 !~ /^ro(,|$)/) bad++;
            for (i=7; i<=NF; i++) if ($i == "-") {
                if ($(i+1) == "erofs") erofs++;
                break;
            }
        } END { exit (count != 1 || bad || erofs != 1) }' /proc/self/mountinfo || {
            stock_inventory_log "Composer outer bind mount check failed: $destination"
            return 1
        }
    done
    "$composer_runtime" outer-label-binds || {
        stock_inventory_log 'Composer outer bind label check failed'
        return 1
    }
    stock_inventory_log 'Composer exact outer linker and 30 factory libraries bound with verified labels'
)

# Read kernel registration data only. Do not open the existing devices.
stock_composer_node() (
    name=$1
    mode=$2
    owner=$3
    required=${4:-yes}
    set +f
    found=
    for sysnode in /sys/dev/char/*; do
        [ -L "$sysnode" ] && [ -r "$sysnode/uevent" ] || continue
        "$bb" grep -Fxq "DEVNAME=$name" "$sysnode/uevent" || continue
        [ -z "$found" ] || return 1
        found=${sysnode##*/}
    done
    if [ -z "$found" ]; then
        if [ "$required" != no ]; then
            stock_inventory_log "Composer required device unavailable path=/dev/$name"
            return 1
        fi
        stock_inventory_log "Composer optional device unavailable path=/dev/$name"
        return 0
    fi
    case $found in *[!0-9:]*) return 1 ;; esac
    major=${found%:*}
    minor=${found#*:}
    case $major$minor in *[!0-9]*) return 1 ;; esac
    [ -n "$major" ] && [ -n "$minor" ] && [ "$major" -ge 1 ] || return 1
    dest=$composer_root/dev/$name
    [ ! -L "$dest" ] && [ ! -e "$dest" ] &&
        "$bb" mknod -m "$mode" "$dest" c "$major" "$minor" &&
        "$bb" chown "$owner" "$dest"
)

stock_composer_devices() (
    root=$composer_root
    pvr_marker=/grizzly-inventory/ram-composer-pvr-labels
    pvr_required=no
    if [ -e "$pvr_marker" ] || [ -L "$pvr_marker" ]; then
        [ -f "$pvr_marker" ] && [ ! -L "$pvr_marker" ] || return 1
        pvr_required=yes
    fi
    if ! { "$bb" mount -t tmpfs -o mode=0755,nosuid,noexec,size=16m tmpfs "$root/dev" &&
        "$bb" mount --bind /proc "$root/proc" &&
        "$bb" mount --bind /sys "$root/sys" &&
        "$bb" mount -t selinuxfs -o nosuid,nodev,noexec selinuxfs "$root/sys/fs/selinux" &&
        "$bb" mkdir -m 0755 "$root/dev/binderfs" "$root/dev/dri" "$root/dev/dma_heap" "$root/dev/socket" &&
        "$bb" mount -t binder -o stats=global binder "$root/dev/binderfs" &&
        "$composer_runtime" binder; }; then
        stock_inventory_log 'Composer private /dev refused step=mount-binder'
        return 1
    fi
    if ! { "$bb" mknod -m 0666 "$root/dev/null" c 1 3 &&
        "$bb" mknod -m 0666 "$root/dev/zero" c 1 5 &&
        "$bb" mknod -m 0666 "$root/dev/random" c 1 8 &&
        "$bb" mknod -m 0666 "$root/dev/urandom" c 1 9 &&
        "$bb" mknod -m 0600 "$root/dev/kmsg" c 1 11 &&
        "$bb" mknod -m 0600 "$root/dev/console" c 5 1; }; then
        stock_inventory_log 'Composer private /dev refused step=base-nodes'
        return 1
    fi
    for _composer_try in 1 2 3 4 5; do
        [ -d /sys/class/drm/card0-DSI-1 ] && break
        "$bb" sleep 1 || return 1
    done
    if [ ! -d /sys/class/drm/card0-DSI-1 ]; then
        stock_inventory_log 'Composer private /dev refused step=dsi-connector'
        return 1
    fi
    if ! { \
        stock_composer_node dri/card0 0666 0:1003 &&
        stock_composer_node dri/renderD128 0666 0:1003 &&
        stock_composer_node pvr_sync 0666 1000:1003 "$pvr_required" &&
        stock_composer_node dma_heap/system 0444 1000:1000 &&
        stock_composer_node dma_heap/system-uncached 0444 1000:1000 &&
        stock_composer_node dma_heap/system-secure 0444 1000:1000 no; }; then
        stock_inventory_log 'Composer private /dev refused step=device-nodes'
        return 1
    fi
    if "$composer_runtime" dri-binds; then
        :
    else
        guard_result=$?
        stock_inventory_log "Composer private /dev refused step=dri-label-binds code=$guard_result"
        return 1
    fi
    block_nodes=$("$bb" find "$root/dev" -type b -print) || return 1
    if [ -n "$block_nodes" ]; then
        stock_inventory_log 'Composer private /dev refused step=block-node-check'
        return 1
    fi
    stock_inventory_log 'Composer private /dev prepared without block nodes'
)

stock_composer_gpu_clock_ready() (
    provider=/sys/bus/platform/devices/34812000.gpu_pf_state
    node=/sys/firmware/devicetree/base/gpu_pf_state@34809000
    # shellcheck disable=SC2016
    "$bb" awk '$1 == "gpu_pf_state" { count++ } END { exit (count != 1) }' /proc/modules ||
        return 1
    for _composer_try in 1 2 3; do
        if [ -d "$node" ] && [ -L "$provider/of_node" ] && [ -L "$provider/driver" ] &&
            [ "$("$bb" readlink -f "$provider/of_node")" = "$node" ] &&
            [ "$("$bb" readlink -f "$provider/driver")" = \
                /sys/bus/platform/drivers/google-gpu-pf-state ]; then
            stock_inventory_log 'Composer GPU clock provider bound before pvrsrvkm'
            return 0
        fi
        "$bb" sleep 1 || return 1
    done
    return 1
)

stock_composer_trusty_ipc_ready() (
    # trusty-ipc creates this class device only after its virtio transport
    # receives GO_ONLINE. pvrsrvkm's default TIPC channel returns -ENOENT
    # before that point, even when trusty-core and trusty-ipc are loaded.
    # shellcheck disable=SC2016
    "$bb" awk '$1 == "trusty_virtio" { count++ } END { exit (count != 1) }' /proc/modules ||
        return 1
    for _composer_try in 1 2 3 4 5; do
        if [ -L /sys/class/trusty_ipc/trusty-ipc-dev0 ] &&
            [ -e /sys/class/trusty_ipc/trusty-ipc-dev0 ]; then
            stock_inventory_log 'Composer Trusty IPC online before pvrsrvkm'
            return 0
        fi
        "$bb" sleep 1 || return 1
    done
    return 1
)

stock_composer_run() {
    composer_receive_deadline=60
    composer_ram_deadline=68
    composer_handoff_deadline=72
    if [ -f /grizzly-inventory/ram-composer-exec-trace ] &&
       [ ! -L /grizzly-inventory/ram-composer-exec-trace ]; then
        composer_receive_deadline=38
        composer_ram_deadline=40
        composer_handoff_deadline=41
    fi
    if [ -e /grizzly-inventory/ram-composer-late-usb ] ||
       [ -L /grizzly-inventory/ram-composer-late-usb ]; then
        if [ ! -f /grizzly-inventory/ram-composer-late-usb ] ||
           [ -L /grizzly-inventory/ram-composer-late-usb ] ||
           [ ! -f /grizzly-inventory/ram-composer-exec-trace ] ||
           [ -L /grizzly-inventory/ram-composer-exec-trace ]; then
            stock_composer_fail late-usb-marker
            return 1
        fi
        composer_receive_deadline=100
        composer_ram_deadline=108
        composer_handoff_deadline=112
    fi
    if ! { [ "$$" -eq 1 ] && stock_composer_timer_alive && stock_composer_guard_recheck &&
        [ -r /proc/bootconfig ] && [ -r /proc/cmdline ] &&
        ! "$bb" grep -q 'androidboot\.init_rc' /proc/bootconfig /proc/cmdline; }; then
        stock_composer_fail pre-receive
        return 1
    fi
    if ! { stock_panel_check_dp_off /sys/firmware/devicetree/base &&
        (panel_other_buses='3a1ca000.i2c 3bdcb000.i2c'; stock_panel_scope_i2c /sys) &&
        stock_usb2_test "$bb" composer-receiver &&
        stock_composer_i2c_check && stock_composer_guard_recheck &&
        stock_composer_check_time "$composer_receive_deadline"; }; then
        stock_composer_fail receive
        return 1
    fi
    if ! { stock_composer_payload && stock_composer_partitions &&
        stock_composer_subcontext_path && stock_composer_mnt &&
        stock_composer_apex com.android.runtime 0 &&
        stock_composer_apex com.android.i18n 1 &&
        stock_composer_linker_views && stock_composer_bootstrap_linker &&
        stock_composer_outer_linker && stock_composer_outer_labels &&
        stock_composer_check_time "$composer_ram_deadline"; }; then
        stock_composer_fail ram-root
        return 1
    fi
    if ! { stock_composer_trace_arm && stock_inventory_modules load "$composer_manifest" &&
        "$bb" insmod "$composer_home/modules/rust_binder.ko" >/dev/kmsg 2>&1; }; then
        stock_composer_fail module-load
        return 1
    fi
    if ! stock_composer_gpu_clock_ready; then
        stock_composer_fail gpu-clock-provider
        return 1
    fi
    if ! stock_composer_trusty_ipc_ready; then
        stock_composer_fail trusty-ipc
        return 1
    fi
    if ! "$bb" insmod "$composer_home/modules/pvrsrvkm.ko" >/dev/kmsg 2>&1; then
        stock_composer_fail gpu-module
        return 1
    fi
    if ! stock_composer_devices; then
        stock_composer_fail private-dev
        return 1
    fi
    if ! stock_composer_trace_start; then
        stock_composer_fail trace-start
        return 1
    fi
    if ! stock_composer_guard_recheck; then
        stock_composer_fail final-guard
        return 1
    fi
    if ! stock_composer_check_time "$composer_handoff_deadline"; then
        stock_composer_fail handoff-deadline
        return 1
    fi
    stock_inventory_log 'Composer restricted Android handoff begins with guarded UFS and live return timer'
    exec "$composer_runtime" android
}

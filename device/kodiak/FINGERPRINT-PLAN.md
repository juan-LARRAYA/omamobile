<!-- SPDX-License-Identifier: MIT -->
# Fingerprint plan: Qualcomm ultrasonic qbt_handler, Trusty TIPC, and RPMB guard (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 ultrasonic fingerprint (`odm:qcom,qbt-handler` / `qbt_handler.ko` coupled to `goog_touch_interface` `input1`), RPMB/NV `ro=1` invariants (`persist`/`mfg_data` `ro=1`, `/dev/sg*` absent, no panel LHBM required), and Trusty DT/TIPC rescue state (`trusty:virtio` unbound `-ENOENT`) hardware-verified; mainline Tier 6–7 Trusty and touchscreen DTS nodes compiled and schema-verified offline (`status = "disabled"`).** Unlike `cheetah`'s Goodix optical sensor (`goodix-fp` + OLED LHBM), `kodiak` uses Qualcomm ultrasonic hardware (`qbt_handler`), eliminating the panel LHBM dependency while retaining the Trusty `storageproxyd` / UFS RPMB / `persist` / `mfg_data` security boundary. Offline on `linux-omamobile` local staging branches (not yet published on GitHub: `malibu-tier6-soc-complete` and `malibu-tier7-spmi-drivers`), `trusty*.o`, `synaptics_tcm.o`, and disabled DTS nodes passed `ARCH=arm64 LLVM=1 W=1 KCFLAGS="-Werror"`, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Preserve RPMB, `persist`, `mfg_data`, and `trusty_userdata` integrity (`ro=1`)**: never allow `storageproxyd` or RPMB writes until NV backups are verified and human approval is explicit (first RPMB write irreversibly alters Slot A secure storage state).
2. **Offline vendor audit (`Stage F0`)**: extract HAL (`IFingerprint` AIDL), Trusty TA, and `qbt_handler` character-device/netlink ABI from the owner's factory image without touching the phone.
3. **Mainline `trusty` + `qbt-handler` + `synaptics_tcm` integration (`Stage F1`)**: bring up `/dev/trusty-ipc-dev0` (`com.android.trusty.apploader`), `qbt` touch coordination without Android `goog_touch_interface`, and `omamobile-fp-shim` / `omamobile-fp-bridge`.
4. **Lock-screen unlock (`Stage F2`)**: connect `fprintd` and `libfprint` (`omamobile_udfps`) to Omarchy's lock screen (`pam_fprintd`) with a software placement target (no LHBM).

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier6-soc-complete`, `malibu-tier7-spmi-drivers` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 Ultrasonic `qbt_handler` and `goog_touch_interface` coupling (`D1/`)

| What | Value | Evidence |
| --- | --- | --- |
| Sensor hardware & IRQ | Qualcomm ultrasonic under-display sensor (`odm:qcom,qbt-handler`), `qbt_handler.ko` probes `irq 498 gpio 721`, `qbt_probe: exit : 0` | `D1/dmesg` [V] |
| Touch-driver coupling | `qbt:qbt_touch_connect: Connected device: input1` binds in-kernel to `goog_touch_interface` (`gti.0` / `synaptics_tcm_touch` `S3916TGA1A0` on `da2c000.spi` `spi8.0` -> `/dev/input/event1`, handlers `event1 qbt_touch`, `X[0..13439] Y[0..29919]`) | `D1/dmesg`, `D1/procfs` (`/proc/bus/input/devices`) [V] |
| No panel LHBM required | Ultrasonic acoustic capture needs no OLED local high-brightness mode (unlike Goodix optical LHBM on `cheetah`) | `D1/dmesg`, `device/cheetah/FINGERPRINT-PLAN.md` [V] |
| `gti.0` direct-Linux readiness | `/sys/devices/virtual/goog_touch_interface/gti.0/self_test` returns `result: PASS`; `BRINGUP-NOTES.md` documents direct Linux evdev operation with `offload_enabled=0`, `v4l2_enabled=0`, `force_active=1`, `sensing_enabled=1`, `irq_enabled=1` | `D1/live sysfs`, `D1/BRINGUP-NOTES.md` [V] |

### 1.2 Trusty TIPC, RPMB guard, and NV safety state (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live Trusty DT & rescue state | `/trusty` (`compatible = "android,trusty-smc-v1"`, `8` child nodes); `trusty_core` and `trusty-irq` are bound in rescue, while `trusty:virtio` is unbound (`0` virtio devices, `tipc_create_channel` returns `-ENOENT`, `errno = 2`, `/dev/trusty-ipc-dev0` absent) | `D1/live DT`, `D1/dmesg`, `D1/devfs` [V] |
| RPMB & NV `ro=1` guard audit | Read-only sysfs and devfs inspection confirmed `persist` and `mfg_data` `ro = 1`, `/dev/sg*` RPMB device node absent, `/dev/trusty-ipc-dev0` absent (`com.android.trusty.apploader` unreachable), and all `108` UFS nodes `ro = 1` (zero writes to NV, RPMB, or Trusty) | `D1/live sysfs`, `D1/devfs` [V] |
| Off-device NV backup status | Initial read-only Stock-D1 NV-rescue RAM backup (`2026-12-03`, `ro=1` across all 108 UFS nodes) pulled all 13 calibration/recovery partitions (`persist`, `nvdata`, `nvram`, `protect_f`, `protect_s`, `modemdp`, `modem_a`, `modem_b`, `devinfo`, `trusty_persist`, `trusty_userdata`, `metadata`, `mfg_data`) with SHA-256 verification on-device and across two independent host disks; any subsequent stock Android boot rewrites radio/calibration partitions and requires a fresh 13-partition backup (`SUSPEND-PLAN.md` Gate S3) | `B1/NOTES.md`, `B1/BRINGUP-NOTES.md` [V] |
| Mainline Trusty & touch staging | Disabled `trusty` (`android,trusty-smc-v1`, `android,trusty-irq-v1`, `android,trusty-log-v1`, `android,trusty-virtio-v1`) in `malibu.dtsi` (`L/malibu-tier6-soc-complete`, local staging branch not yet published on GitHub); disabled `touchscreen@0` (`"synaptics,tcm-spi", "syna,s3908"`) on `aoss_pg_spi2` (`google,spi`) in `malibu-kodiak.dts` and `synaptics_tcm` DT compatible match published in [`omamobile/linux-omamobile#358`](https://github.com/omamobile/linux-omamobile/pull/358) (draft, pending human DCO) | `L/malibu-tier6-soc-complete`, `omamobile/linux-omamobile#358` [V] |

### 1.3 Open unknowns (`[U]`)

1. Exact `qbt_handler.ko` character device (`/dev/qbt*`), netlink family, `ioctl` struct layout, power rails/pinctrl (`gpio 721`), and SPI ownership between AP and TEE (`[U]`).
2. Whether `kodiak` fingerprint matching runs as a Trusty TA (`*.app` over `/dev/trusty-ipc-dev0`) or a QSEE-wrapped TA inside `tzsw`, and which AIDL `IFingerprint` interface version the vendor HAL implements (`[U]`).
3. Whether `qbt_handler` depends on `gti.0` `offload_enabled=0` / `v4l2_enabled=0` touch-down callbacks or can receive finger-down notifications from mainline `synaptics_tcm` / userspace evdev (`[U]`).

---

## 2. Design and options

1. **Reuse `cheetah`'s chroot + `omamobile-fp-bridge` + `libfprint` (`omamobile_udfps`) architecture rather than attempting a clean-room `libfprint` sensor driver:**
   - Like Goodix `g7.app` on `cheetah`, Qualcomm 3D Sonic matching, template encryption, and anti-spoofing execute inside signed TEE firmware (`[I]`). Keeping `fprintd -> libfprint (omamobile_udfps) -> bridge.sock -> omamobile-fp-bridge -> omamobile-fp-shim.so -> vendor AIDL HAL` isolates proprietary binaries inside the owner-extracted chroot (`CONTRIBUTING.md` §1, §7).
2. **Eliminate panel LHBM dependencies:**
   - `cheetah` required `local_hbm_mode` and `local_hbm_max_timeout` panel support in `panel-samsung-s6e3hc4.c` (`device/cheetah/FINGERPRINT-PLAN.md`). `kodiak`'s ultrasonic sensor needs no high-brightness OLED flash, so `panel-gs-pkcgda.c` stays free of LHBM complexity; only a lock-screen target ring is required in userspace (`[V]`/`[I]`).
3. **Decouple `qbt-handler` touch notifications from `goog_touch_interface`:**
   - Mainline `linux-omamobile` drives `da2c000.spi` with `synaptics_tcm` (`syna,s3908` / `synaptics,tcm-spi`), not Android's `goog_touch_interface`. Audit in Stage F0 whether `omamobile-fp-bridge` (reading `/dev/input/event*`) + a minimal `qbt-handler` platform driver satisfies the HAL (`fps_touch_handler_supported` or ioctl finger-down notification) without porting `goog_touch_interface` (`[I]`).
4. **Enforce `cheetah` §5 pre-RPMB dual-boot safety invariants & consent gating:**
   - Follow `device/cheetah/FINGERPRINT-PLAN.md`'s `TP`/`TD`/`TDP` isolation (`storageproxyd` reads hashed `persist:/ss` and `mfg_data` copies, never live UFS NV partitions, and runs once per boot). Unlike Pixel 7 Pro (`cheetah`) and Pixel 9a (`tegu`), where `storageproxyd` starts automatically, on `kodiak` it waits for an explicit owner consent file (matching Gate F3). Because the first `storageproxyd` write updates the RPMB superblock irreversibly and invalidates Stock Slot A's `TD` state, Gate F3 requires the newest verified read-only NV backup taken after the last stock Android boot plus explicit human confirmation (`[V]`/`[I]`).

---

## 3. What was built (published draft PRs and local staging branches on `linux-omamobile`)

### Kernel (`linux-omamobile`)

| Branch / PR | Subject | Scope |
| --- | --- | --- |
| [`omamobile/linux-omamobile#358`](https://github.com/omamobile/linux-omamobile/pull/358) (`kodiak-shared-driver-compat-and-ufs-export`, draft) | `drivers: add Tensor G6 (Malibu) DT compatible matches and modular UFS helper export` | Includes `synaptics_tcm` DT compatible match (`W=1` clean; pending human DCO) |
| `malibu-tier6-soc-complete` (local staging branch, not yet published on GitHub) | `arm64: dts: google: add Malibu Tier 6 thermal, ramoops, RTC, Trusty, pKVM, AoC, and LWIS nodes` | Disabled `trusty` (`android,trusty-smc-v1`, `irq`, `log`, `virtio`) in `malibu.dtsi`; `trusty*.o` built `W=1` clean |
| `malibu-tier7-spmi-drivers` (local staging branch, not yet published on GitHub) | `arm64: dts: google: reconcile Malibu bus and touch compatibles with live DT` | Disabled `touchscreen@0` (`synaptics,tcm-spi`) on `aoss_pg_spi2` (`google,spi`); `synaptics_tcm.o` built `W=1` clean |

Not built yet: `qbt-handler` kernel driver, `omamobile-fingerprint` `kodiak` chroot extraction mapping in `tools/extract-fingerprint-vendor`, and `qbt` AIDL updates to `omamobile-fp-bridge`.

---

## 4. Risks

- **Irreversible Slot A RPMB desynchronization:** Starting `storageproxyd` and writing RPMB permanently updates the monotonic RPMB counter/superblock relative to Stock Android's `/data/vendor/ss` on Slot A. Never enable `storageproxyd` without explicit human approval and a fresh verified NV backup (`CONTRIBUTING.md` §3.3, `device/cheetah/FINGERPRINT-PLAN.md`).
- **`persist` / `mfg_data` corruption:** Mounting or writing `persist` or `mfg_data` from Linux can destroy per-device sensor/radio calibration. Keep `ro=1` enforced on all UFS partitions (`initramfs/init`) and read only verified copies.
- **CPU hotplug under Trusty (`allow_cpu_offline=0`):** On `cheetah`, Trusty's per-CPU threads panic or wedge if CPUs are taken offline. Preserve `allow_cpu_offline=0` / no CPU hotplug when enabling `trusty` on `malibu` (`[I]`).
- **Missing `trusty-virtio` / TIPC hang:** Loading `trusty-virtio` without verifying `cpm`/EL3 Trusty memory regions can panic or hang boot. Keep `trusty` `status = "disabled"` until tested behind a gated bring-up overlay with `--watchdog` and `/dev/kmsg` capture.

---

## 5. Gated runbook

Ask the human before any flash, reboot, Trusty load, or RPMB step (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / NV / RPMB protections.

### Gate F0 — Read-only Stock D1 `qbt`/Trusty/RPMB baseline (completed on D1)

- **Commands:** Read-only sysfs/devfs/dmesg inspection (writes nothing to NV, RPMB, or Trusty): `grep '^PARTNAME=' /sys/class/block/sd*/uevent`, `cat /sys/class/block/sd*/ro /sys/block/sd*/ro`, `ls -l /dev/sg* /dev/trusty-ipc-dev0 2>&1`, `cat /sys/devices/virtual/goog_touch_interface/gti.0/self_test`, `cat /proc/bus/input/devices`, and `dmesg | grep -E 'qbt|trusty'`.
- **Expect/Pass:** `persist` and `mfg_data` report `ro=1`, `/dev/sg*` and `/dev/trusty-ipc-dev0` are absent (`tipc_create_channel` returns `-ENOENT`), `gti.0/self_test` returns `result: PASS`, and `sda..sde/ro == 1`.
- **Stop if:** Any UFS disk/partition has `ro != 1` or RPMB/TIPC appears writable.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate F1 — Offline vendor HAL/TA/ioctl extraction & Trusty compile check (partially completed)

- **Commands:** Extract fingerprint HAL, init `.rc`, Trusty TA binaries, and `vintf` AIDL manifest from the owner's factory `vendor.img` offline; audit `qbt_handler.ko` `/dev/*` ioctls, regulators, and `gpio 721` DT node; verify `trusty*.o`, `dt_binding_check`, and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` offline (local staging branch `malibu-tier6-soc-complete`).
- **Expect/Pass:** Complete `qbt_handler` UAPI/DT specification and `IFingerprint` AIDL contract documented without committing vendor binaries; `0` kernel compile/schema warnings.
- **Stop if:** Vendor binaries require undocumented QSEE/TA transport incompatible with `trusty-ipc` or DT schema fails.
- **Rollback:** None (offline).
- **Risk:** None.

### Gate F2 — Mainline `trusty` TIPC + `qbt-handler` read-only probe (RPMB writes disabled)

- **Commands:** On Slot B with a bring-up overlay enabling `trusty` (`trusty-virtio` blacklisted at boot) and `--watchdog` + `/dev/kmsg` streaming: `modprobe trusty-core trusty-irq trusty-log trusty-virtio`, verify `/dev/trusty-ipc-dev0` appears and `com.android.trusty.apploader` answers read-only without starting `storageproxyd` or exposing `/dev/sg*` RPMB.
- **Expect/Pass:** `/dev/trusty-ipc-dev0` opens cleanly, zero SMC aborts, `ro=1` holds on all `persist`/`mfg_data`/RPMB paths.
- **Stop if:** Trusty SMC panic, CPU stall, or unexpected UFS/RPMB access.
- **Rollback:** Reboot without overlay (`trusty` `status = "disabled"`).
- **Risk:** Medium.

### Gate F3 — Human-approved `storageproxyd` consent, `omamobile-fp-bridge`, and `fprintd` unlock

- **Commands:** After confirming the newest verified read-only NV backup taken after the last stock Android boot (all 13 calibration/recovery partitions including `persist`, `mfg_data`, and `trusty_userdata` `SHA256SUMS`, per [`SUSPEND-PLAN.md`](SUSPEND-PLAN.md#gate-s3--detached-cable-out-s2idle-floor-omamobile-sleepd--power-ab--post-stock-nv-backup) Gate S3) and creating the owner's `storageproxyd` consent file with explicit human sign-off for the first irreversible Slot B RPMB `storageproxyd` write: stage `tools/extract-fingerprint-vendor` for `kodiak`, start `omamobile-fp.service`, enroll a test finger via `fprintd-enroll`, and test lock-screen unlock.
- **Expect/Pass:** `fprintd-verify` matches enrolled print and unlocks Omarchy's lock screen cleanly across `s2idle` cycles without LHBM.
- **Stop if:** `storageproxyd` reports TDP hash mismatch, enrollment hangs, or HAL crashes.
- **Rollback:** Stop/disable `omamobile-fp.service` (note Slot A `TD` will require re-enrollment or wipe if RPMB counter advanced).
- **Risk:** High (irreversible RPMB counter/superblock update).

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - `qbt_handler.ko` probed cleanly after `goog_touch_interface.ko` (`irq 498 gpio 721`, `qbt_touch_connect: Connected device: input1` `/dev/input/event1` `synaptics_tcm_touch`).
  - Read-only sysfs/devfs checks (writes nothing): `persist` and `mfg_data` `ro=1`, `/dev/sg*` and `/dev/trusty-ipc-dev0` absent (`tipc_create_channel` returns `-ENOENT`), `gti.0/self_test` returns `result: PASS`, and `108/108` UFS nodes remain `ro=1`.
- **2026-12-05 (Offline compile & schema check on local staging branches `malibu-tier6-soc-complete` and `malibu-tier7-spmi-drivers`, not yet published on GitHub):**
  - `trusty*.o`, `synaptics_tcm.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Which `/dev/*` device node, netlink protocol, and ioctl commands does `kodiak`'s factory ultrasonic HAL issue to `qbt_handler.ko`?
2. Does `kodiak`'s ultrasonic TA run inside Trusty over `/dev/trusty-ipc-dev0` (like `g7.app`) or behind a separate QSEE/TZ bridge?
3. What power regulators and SPI bus wiring does `odm:qcom,qbt-handler` require when running under mainline `linux-omamobile`?

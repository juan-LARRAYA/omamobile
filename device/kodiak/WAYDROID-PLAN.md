<!-- SPDX-License-Identifier: MIT -->
# Waydroid, PowerVR GPU, drm_g2d, and AVF/pKVM plan (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 PowerVR (`bvnc=70.3.2448.1042`, `trusty:virtio` `-ENOENT`), `drm_g2d` (`card1` / `card1-Writeback-4`), `/proc/config.gz` (`8` Waydroid kernel gaps), Mesa stack, and AVF/pKVM DT facts hardware-verified; mainline Tier 6 Trusty and pKVM bindings + disabled DTS nodes compiled and schema-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue on Slot B with all `108` UFS nodes `ro=1`, `pvrsrvkm` (`bvnc = 70.3.2448.1042`) fails `tipc_create_channel(gpu_secure)` with `-ENOENT` because `trusty:virtio` is unbound, leaving `/dev/dri/renderD128` absent and selecting Mesa CPU SwiftShader/llvmpipe fallback; `/sys/class/drm/card1` (`drm_g2d`, `google,g2d-drm-device`) exists in sysfs (`card1-Writeback-4`) without a `/dev/dri/card1` devnode; live `/proc/config.gz` lacks `8` required/extended Waydroid kernel flags; and `/sys/firmware/devicetree/base` exposes `avf`, `pkvm_assignable_devices`, `pkvm_smmu_v3_prot_reg@100000000`, `trusty`, and pKVM reserved-memory nodes with `/dev/kvm` absent. Offline on `linux-omamobile` local staging branch `malibu-tier6-soc-complete` (not yet published on GitHub), the Trusty and pKVM bindings, `trusty*.o`, and disabled DTS nodes passed `ARCH=arm64 LLVM=1 W=1`, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Software-rendered Waydroid / Mesa fallback readiness (`SwiftShader` / `llvmpipe` + `drm_g2d` writeback)**: unblock Waydroid containers on `linux-omamobile` by enabling the `8` missing kernel `CONFIG_*` flags (plus binder/ashmem) while GPU 3D stays on CPU fallback.
2. **Hardware 2D blit / writeback (`drm_g2d` `card1`)**: expose `/dev/dri/card1` cleanly on mainline or evaluate compositor/Waydroid frame-composition acceleration.
3. **PowerVR DXT GPU (`bvnc = 70.3.2448.1042`) & Trusty `gpu_secure` path**: track upstream Imagination `powervr` DRM + Mesa `pvr` / `zink` gap vs Stock `pvrsrvkm` + `trusty:virtio` dependency.
4. **AVF / pKVM (`avf`, `pkvm_assignable_devices`, `pkvm_smmu_v3_prot_reg@100000000`)**: document live DT/EL2 virtualization topology before any KVM/pKVM guest enablement.

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branch (`malibu-tier6-soc-complete` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 PowerVR GPU, Trusty `gpu_secure`, and Mesa fallback (`D1/`)

| What | Value | Evidence |
| --- | --- | --- |
| PowerVR BVNC & upstream gap | `pvrsrvkm` targets `bvnc = 70.3.2448.1042` (`rgx.fw.signed.70.3.2448.1042`, Imagination DXT/CXTP architecture); upstream Linux `powervr` DRM currently supports only older Rogue GPUs (`33.15.11.3`, `36.52.104.182`, `36.53.104.796`) | `D1/dmesg`, `D1/live sysfs` [V] |
| Trusty `gpu_secure` failure | `pvrsrvkm` `tipc_create_channel(gpu_secure)` fails with `-ENOENT` (`errno = 2`) because `trusty:virtio` is unbound in rescue; `/dev/dri/renderD128` is absent | `D1/dmesg`, `D1/devfs` (`/dev/dri/`) [V] |
| Live `/run/omarchy-root` Mesa stack | `50_mesa.json` (`libEGL_mesa.so.0`), `panfrost_icd.json` (`libvulkan_panfrost.so`, `1.4.354`), `43` DRI drivers (`swrast_dri.so`, `kms_swrast_dri.so`, `zink_dri.so`), no Lavapipe (`lvp_icd`) or PowerVR ICD, `vulkaninfo` / `eglinfo` absent; CPU SwiftShader/llvmpipe fallback required | `D1/rootfs` (`/usr/share/vulkan/icd.d/`, `/usr/lib/dri/`) [V] |
| Display PRIME limitation | `vs_drm` (`card0`) lacks `dma_buf` `get_sg_table` PRIME support (`-ENOSYS` on cross-device dmabuf import) | `D1/BRINGUP-NOTES.md` [V] |

### 1.2 `drm_g2d` (`card1`) sysfs state (`D1/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live DRM cards | `/sys/class/drm/card0` (`vs-drm`, `/dev/dri/card0` present, `1344x2992@120Hz`) and `/sys/class/drm/card1` (`drm_g2d`, `226:1`, `compatible = "google,g2d-drm-device"`, `card1-Writeback-4`; `/dev/dri/card1` devnode absent in static rescue `/dev/dri/`) | `D1/live sysfs`, `D1/devfs` (`/sys/class/drm/`, `/dev/dri/`) [V] |

### 1.3 Verified `/proc/config.gz` Waydroid kernel gaps (`D1/`)

Live Stock-D1 `/proc/config.gz` (`6.12.81`) has `CONFIG_ANDROID_BINDER_IPC=y`, `CONFIG_ANDROID_BINDERFS=y`, `CONFIG_ASHMEM=y`, `CONFIG_PSI=y`, `CONFIG_BRIDGE=y`, `CONFIG_VETH=y`, `CONFIG_OVERLAY_FS=y`, and `CONFIG_NETFILTER_XTABLES=y`, while missing **8** required/extended Waydroid options:

| Missing/Mismatched Option | Observed in Stock-D1 `6.12.81` | Expected for Waydroid | Evidence |
| --- | --- | --- | --- |
| `CONFIG_NETFILTER_XTABLES_LEGACY` | unset (required) | `y` | `D1/procfs` (`zcat /proc/config.gz`) [V] |
| `CONFIG_CGROUP_DEVICE` | `=n` | `y` | `D1/procfs` (`zcat /proc/config.gz`) [V] |
| `CONFIG_PID_NS` | `=n` | `y` | `D1/procfs` (`zcat /proc/config.gz`) [V] |
| `CONFIG_IPC_NS` | unset | `y` | `D1/procfs` (`zcat /proc/config.gz`) [V] |
| `CONFIG_NF_TABLES` | `=n` (`/usr/sbin/nft -c -f` fails with `netlink: Error: cache initialization failed: Invalid argument`) | `y` or `m` | `D1/procfs`, `D1/nft -c` [V] |
| `CONFIG_NF_TABLES_INET` | unset | `y` or `m` | `D1/procfs` (`zcat /proc/config.gz`) [V] |
| `CONFIG_NFT_NAT` | unset | `y` or `m` | `D1/procfs` (`zcat /proc/config.gz`) [V] |
| `CONFIG_NFT_MASQ` | unset | `y` or `m` | `D1/procfs` (`zcat /proc/config.gz`) [V] |

In addition, live `/run/omarchy-root` currently lacks active `/dev/binder*`, `/dev/ashmem`, and the `waydroid` binary.

### 1.4 AVF / pKVM DT and runtime state (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live virtualization runtime | `/dev/kvm` absent and `/sys/hypervisor` empty in Stock-D1 rescue (KVM/pKVM guest hypervisor disabled in rescue) | `D1/devfs`, `D1/live sysfs` [V] |
| Live Stock DT virtualization nodes | `/avf`, `/pkvm_assignable_devices` (`compatible = "pkvm,device-assignment"`), `/pkvm_smmu_v3_prot_reg@100000000` (`compatible = "pkvm,smmu-v3-block-region"`), `/trusty` (`compatible = "android,trusty-smc-v1"`), `/reserved-memory/pkvm_guest_firmware` (`compatible = "linux,pkvm-guest-firmware-memory"`), `/reserved-memory/pkvm_iommu_cma` (`compatible = "pkvm,cma", "shared-dma-pool"`) | `D1/live DT` [V] |
| Mainline Tier 6 staging | `vendor-prefixes.yaml` (`pkvm`), `linux,pkvm-guest-firmware.yaml`, `pkvm,cma.yaml`, `pkvm,smmu-v3-block-region.yaml`, `pkvm_guest_firmware` (`0x8af00000`) / `pkvm_iommu_cma` reserved-memory + disabled `trusty` and `pkvm_smmu_v3_prot_reg@100000000` in `malibu.dtsi`; `trusty*.o` builds `W=1` clean | `L/malibu-tier6-soc-complete` (local staging branch) [V] |

---

## 2. Design and options

1. **Decouple Waydroid bring-up from PowerVR 3D acceleration:**
   - Because PowerVR `70.3.2448.1042` has neither upstream `powervr` DRM support nor an active `trusty:virtio` `gpu_secure` channel today, Waydroid on `kodiak` must target CPU Mesa (`SwiftShader` / `llvmpipe`, with `lvp_icd.aarch64.json` / `zink` evaluation only once Vulkan/DRI ICDs are packaged) over mainline `malibu-dc9x00` KMS first.
2. **Close the `8` Waydroid kernel config gaps in `omamobile`'s `linux-omamobile` config:**
   - Ensure `CONFIG_ANDROID_BINDERFS=y`, `CONFIG_ANDROID_BINDER_IPC=y`, `CONFIG_PSI=y`, `CONFIG_BRIDGE=y`, `CONFIG_VETH=y`, `CONFIG_OVERLAY_FS=y`, `CONFIG_CGROUP_DEVICE=y`, `CONFIG_PID_NS=y`, `CONFIG_IPC_NS=y`, `CONFIG_NF_TABLES=y/m`, `CONFIG_NF_TABLES_INET=y/m`, `CONFIG_NFT_NAT=y/m`, `CONFIG_NFT_MASQ=y/m`, and `CONFIG_NETFILTER_XTABLES_LEGACY=y` (where required by legacy `iptables`/`waydroid-net.sh` scripts, or verify `nftables` backend) are present in `kernel/configs/omamobile.config` + `device/kodiak/kernel.config`.
3. **Evaluate `drm_g2d` (`card1`) and `vs-drm` PRIME separately:**
   - `card1` (`google,g2d-drm-device`) provides 2D writeback/blit when its devnode is exposed, whereas `vs-drm` (`card0`) lacks `dma_buf` `get_sg_table` in Stock D1. On mainline `malibu-dc9x00`, standard DRM GEM/PRIME DMA-buf support resolves cross-device import cleanly without `vs-drm` hacks.
4. **Stage AVF/pKVM DT nodes `disabled` and preserve `pkvm_guest_firmware` reserved-memory:**
   - Keep `pkvm_guest_firmware@8af00000` and `pkvm_iommu_cma` accurately reserved in `malibu.dtsi` so Linux never allocates EL2/pKVM memory, while keeping `pkvm_smmu_v3_prot_reg@100000000` and `trusty` `status = "disabled"` until EL2/KVM boot state is verified.

---

## 3. What was built (local staging branch on `linux-omamobile`, not yet published on GitHub)

| Local staging branch | Subject | Scope |
| --- | --- | --- |
| `malibu-tier6-soc-complete` (not yet published) | `dt-bindings: google: add Malibu Tier 6 thermal, RTC, pKVM, AoC, and LWIS bindings` | `vendor-prefixes.yaml` (`pkvm`), `linux,pkvm-guest-firmware.yaml`, `pkvm,cma.yaml`, `pkvm,smmu-v3-block-region.yaml` |
| `malibu-tier6-soc-complete` (not yet published) | `arm64: dts: google: add Malibu Tier 6 thermal, ramoops, RTC, Trusty, pKVM, AoC, and LWIS nodes` | `pkvm_guest_firmware`, `pkvm_iommu_cma`, disabled `trusty` (`android,trusty-smc-v1` + `virtio`) and `pkvm_smmu_v3_prot_reg@100000000` in `malibu.dtsi` |

Checks (local staging branch `malibu-tier6-soc-complete`, offline): `trusty.o`, `trusty-irq.o`, `trusty-log.o`, `trusty-virtio.o`, `trusty-ipc.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (pending human DCO `Signed-off-by:`).

---

## 4. Risks

- **Memory corruption if `pkvm_guest_firmware` / `gpu_fw` carveouts mismatch ABL:** Under-reserving or overlapping `pkvm_guest_firmware`, `pkvm_iommu_cma`, or `gpu_fw@b9f00000` (`33 MiB` `no-map`) corrupts EL2/GPU firmware memory silently. Keep exact Stock `reserved-memory` boundaries verified against `/proc/iomem` (`CONTRIBUTING.md` §5.3, `0` overlaps).
- **Missing `trusty:virtio` blocks `pvrsrvkm` `gpu_secure`:** Trying to load `pvrsrvkm` or secure GPU firmware without `trusty:virtio` and `gpu_secure` TIPC causes `-ENOENT` failures or SMC hangs.
- **CPU thermal load under SwiftShader/llvmpipe:** Running full Android UI in Waydroid via CPU SwiftShader/llvmpipe drives high `BIG`/`MID`/`DSU` load; ensure Malibu thermal zones (`19` zones) and fanless throttling are active before long Waydroid sessions.
- **Container network firewall rules (`nft` vs `xtables`):** Missing `CONFIG_NF_TABLES*` or `CONFIG_NETFILTER_XTABLES_LEGACY` breaks Waydroid NAT/bridge isolation (`waydroid-net.sh`) or fails closed (`nft -c -f` `Invalid argument`).

---

## 5. Gated runbook

Ask the human before any flash, reboot, or container/virtualization bring-up step (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate W0 — Read-only PowerVR, `drm_g2d`, `/proc/config.gz`, Mesa, and AVF baseline (completed on D1)

- **Commands:** Read-only inspection (writes nothing): `malibu-stock-kms-probe --dump --card /dev/dri/card0`, `ls -l /dev/dri/ /sys/class/drm/ /dev/binder* /dev/ashmem /dev/kvm /sys/hypervisor/ /dev/trusty* 2>&1`, `cat /sys/class/drm/card*/device/uevent /sys/class/drm/card*/dev`, `dmesg | grep -E 'pvrsrvkm|pvr|g2d|trusty|gpu_secure'`, `ls /usr/share/vulkan/icd.d/ /usr/lib/dri/`, `zcat /proc/config.gz | grep -E 'CONFIG_(ANDROID_BINDER|ASHMEM|PSI|BRIDGE|VETH|OVERLAY_FS|NETFILTER_XTABLES_LEGACY|CGROUP_DEVICE|PID_NS|IPC_NS|NF_TABLES|NFT_NAT|NFT_MASQ)'`, `/usr/sbin/nft -c -f ...` (syntax check only), `ls /sys/firmware/devicetree/base/{avf,pkvm_*,trusty,reserved-memory/pkvm_*}`, and `cat /sys/block/sd*/ro`.
- **Expect/Pass:** `bvnc=70.3.2448.1042`, `trusty:virtio` `-ENOENT`, `card0:vs-drm` + `card1:drm_g2d`, exact `8` `/proc/config.gz` gaps recorded, `sda..sde/ro == 1`.
- **Stop if:** Any UFS disk/partition has `ro != 1` or live probe triggers GPU/Trusty hang.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate W1 — Offline kernel config, schema, and Trusty/pKVM compile check (partially completed)

- **Commands:** Audit `kernel/configs/omamobile.config` + `device/kodiak/kernel.config` against all `8` Waydroid flags (`CONFIG_NETFILTER_XTABLES_LEGACY`, `CONFIG_CGROUP_DEVICE`, `CONFIG_PID_NS`, `CONFIG_IPC_NS`, `CONFIG_NF_TABLES`, `CONFIG_NF_TABLES_INET`, `CONFIG_NFT_NAT`, `CONFIG_NFT_MASQ`) plus `ANDROID_BINDER*`, `PSI`, `BRIDGE`, `VETH`, `OVERLAY_FS`; verify local staging branch `malibu-tier6-soc-complete` `trusty*.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `dtc -I dtb -O dts` `/reserved-memory/` region boundaries (`0` overlaps).
- **Expect/Pass:** `0` compiler/schema warnings; `0` `reserved-memory` overlaps; all `8` Waydroid flags satisfied in mainline Omamobile kernel config.
- **Stop if:** Any `reserved-memory` overlap, missing dependency, or schema failure.
- **Rollback:** Adjust kernel config / DTS before booting.
- **Risk:** None.

### Gate W2 — Mainline Waydroid container smoke with CPU Mesa (`llvmpipe`/`SwiftShader`)

- **Commands:** Boot mainline `linux-omamobile` on Slot B (`ro=1` guard active, `malibu-dc9x00` KMS active), verify `/dev/binder*`, `/dev/binderfs`, `nft -c -f`, `waydroid init`, and `waydroid session start` under CPU Mesa (`LIBGL_ALWAYS_SOFTWARE=1` / `llvmpipe` or `SwiftShader`), monitoring `thermal_zone0..18`.
- **Expect/Pass:** Waydroid LXC namespace/cgroup/nftables setup succeeds cleanly and Android container renders frames to Wayland (`sway`/`Hyprland`) without thermal trip or OOM.
- **Stop if:** LXC/binder kernel oops, `nft` failure, or SoC temperature exceeds passive trip thresholds.
- **Rollback:** `waydroid container stop`; remove test config if needed.
- **Risk:** Low-medium.

### Gate W3 — `drm_g2d` (`card1`) & `trusty:virtio` / AVF exploration

- **Commands:** Behind single-feature bring-up overlays (blacklisted modules, `--watchdog`, `/dev/kmsg` streaming), test `trusty` + `trusty-virtio` SMC probe first, then evaluate `drm_g2d` `/dev/dri/card1` devnode and `/dev/kvm` / pKVM EL2 hypervisor support separately.
- **Expect/Pass:** `trusty:virtio` registers `/dev/trusty-ipc-dev0` without SMC abort; `pkvm_guest_firmware` memory remains untouched; `ro=1` holds.
- **Stop if:** Trusty SMC panic, EL2 hyp abort, or SError.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Medium-high.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - PowerVR & Mesa (read-only `dmesg`, `/dev/dri/`, `/usr/share/vulkan/icd.d/`, `/usr/lib/dri/` — writes nothing): `pvrsrvkm` `bvnc=70.3.2448.1042` (unsupported by upstream `powervr` DRM), `trusty:virtio` unbound (`tipc_create_channel` returns `-ENOENT`, `/dev/dri/renderD128` absent), selecting CPU SwiftShader/llvmpipe fallback; `/run/omarchy-root` contains `50_mesa.json` (`libEGL_mesa.so.0`), `panfrost_icd.json` (`1.4.354`), and `43` DRI drivers (`swrast_dri.so`, `kms_swrast_dri.so`, `zink_dri.so`), with `lvp_icd` / `powervr_icd` absent.
  - `drm_g2d` (read-only `/sys/class/drm/card*` and `/dev/dri/` — writes nothing): `card0` (`vs-drm`) + `card1` (`drm_g2d`, `google,g2d-drm-device`, `card1-Writeback-4`, `/dev/dri/card1` absent in static rescue `/dev/dri/`).
  - Waydroid kernel audit (`zcat /proc/config.gz`, `/usr/sbin/nft -c -f` — read-only): Stock-D1 `/proc/config.gz` is missing `8` required/extended flags (`CONFIG_NETFILTER_XTABLES_LEGACY`, `CONFIG_CGROUP_DEVICE`, `CONFIG_PID_NS`, `CONFIG_IPC_NS`, `CONFIG_NF_TABLES`, `CONFIG_NF_TABLES_INET`, `CONFIG_NFT_NAT`, `CONFIG_NFT_MASQ`); `/usr/sbin/nft -c -f` fails closed in rescue (`netlink: Error: cache initialization failed: Invalid argument`) while passing in Docker.
  - AVF / pKVM (read-only `/dev/kvm`, `/sys/hypervisor`, `/sys/firmware/devicetree/base/` — writes nothing): `/dev/kvm` absent, `/sys/hypervisor` empty, and DT nodes `/avf`, `/pkvm_assignable_devices`, `/pkvm_smmu_v3_prot_reg@100000000`, `/trusty`, `/reserved-memory/pkvm_guest_firmware`, and `/reserved-memory/pkvm_iommu_cma` verified live.
- **2026-12-05 (Offline compile & schema check on local staging branch `malibu-tier6-soc-complete`, not yet published on GitHub):**
  - `trusty*.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Should `omamobile`'s `linux-omamobile` config enable `CONFIG_NETFILTER_XTABLES_LEGACY=y` alongside `CONFIG_NF_TABLES=y`/`m` or patch `waydroid-net.sh` to use pure `nftables`?
2. Can `mesa` Lavapipe (`lvp_icd.aarch64.json`) + Zink or native Android SwiftShader (`libGLES*_swiftshader.so`) deliver usable Waydroid UI responsiveness on `kodiak`'s 7-core ARMv9 CPU while Imagination DXT (`70.3.2448.1042`) lacks an open upstream `powervr` driver?
3. Does `kodiak`'s ABL hand off Linux at EL2 (allowing mainline KVM / pKVM once `CONFIG_KVM=y` is enabled) or drop to EL1 behind Android hypervisor firmware?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written.

- `[V]` **Kernel and userspace readiness audit on M/:** read-only inspection on `7.3.0-rc6` confirmed built-in `CONFIG_ANDROID_BINDERFS=y`, `CONFIG_MEMFD_CREATE=y` (`memfd_create` tested), `CONFIG_PSI=y`, `CONFIG_NF_TABLES=y`, namespaces/cgroups, and modular `CONFIG_FUSE_FS` / `CONFIG_IP_NF_IPTABLES` / `CONFIG_IP6_NF_IPTABLES`, while userspace carries `nft`, `iptables`, `libEGL`/`libGLESv2`, and `swrast_dri.so` (with `/dev/dri/renderD128` absent and `/dev/binderfs` not yet mounted).
- `[U]` `waydroid` / `lxc` container startup, Android app runtime behavior, and hardware PowerVR GPU acceleration remain `[U]` on `M/`.

### Mainline 7.3 follow-up (2026-12-13)

- `[V]` **Opt-in Waydroid `arm64_only VANILLA` runtime on `M/`:** with `/dev/binderfs` mounted, `CONFIG_IP_ADVANCED_ROUTER=y` plus `15` netfilter, bridge, policy-routing, and FUSE modules loaded, `ro.hardware.gralloc=default` + `ro.hardware.egl=swiftshader` (software rendering with `/dev/dri/renderD128` absent), and bounded host DNS preflight (`omamobile/omamobile#1383`), an unprivileged LXC Waydroid container reached `sys.boot_completed=1` in `70 s` (`0` tombstones, `eth0` `192.168.240.112/24` HTTPS `200` egress) and rendered `com.android.settings` on the `1344x2992@60Hz` OLED panel before clean unmount and teardown.
- `[U]` Hardware PowerVR DXT (`70.3.2448.1042`) Vulkan/EGL acceleration, an upstream `omamobile-waydroid-check` software-EGL path when `/dev/dri/renderD128` is absent, and Android audio/camera/app parity remain `[U]`.

### Mainline 7.3 follow-up (2026-12-15)

- `[V]` **`omamobile-waydroid 0.1.7`, multi-app, and `s2idle` on `M/`:** with `omamobile-waydroid 0.1.7` (`#1383` DNS wait-resolver: `58 ms` live NM online, `12 ms` live `resolv.conf`, `1031 ms` offline fallback rc `0`), Waydroid (`arm64_only VANILLA`, `gralloc=default`, `egl=angle`, `multi_windows=false`) reached `sys.boot_completed=1` in `61 s` (`0` tombstones), launched `Calculator`, `Jelly`, and `Settings` simultaneously, survived detached `s2idle` (`1/0`, `ServiceSurfaceFlinger:found`, `eth0` HTTPS `200`, `0` container `/dev/sd*` nodes), and tore down cleanly. (Both `2026-12-13` and `2026-12-15` used CPU software rendering with `/dev/dri/renderD128` absent: `2026-12-13` cited the configured `swiftshader.properties` value `ro.hardware.egl=swiftshader`, whereas `2026-12-15` logged `waydroid shell -- getprop ro.hardware.egl` directly (`angle`, LineageOS 20's default ANGLE-over-SwiftShader Vulkan path after `waydroid init -s VANILLA -f`), not an intentional EGL backend change.)
- `[U]` `omamobile-waydroid-check` continues to return `1` when `/dev/dri/renderD128` is absent.

<!-- SPDX-License-Identifier: MIT -->
# Pixel 11 Pro XL (kodiak): UFS plan

Goal: bring up Kodiak's 512 GB Micron UFS 4.1 storage under the clean mainline `malibu-tier3-ufs` driver behind both host-level read-only enforcement (`UFSHCD_QUIRK_READ_ONLY` / `read_only=1`) and the initramfs storage guard (`ro=1` on every LUN and partition outside `UFS_RW`), verify all 5 LUNs (`sda`–`sde`) and 103 partitions by GPT `PARTNAME` with zero writes to calibration or Slot A, and only later gate Slot-B / `userdata` writes behind explicit human approval.

**Status (2026-12-05):** **Read-only UFS hardware-verified on Stock D1 and early `v73`; clean mainline `malibu-tier3-ufs` (local staging branch, not yet published on GitHub) compiled and schema-verified offline (pending clean live boot).** In Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue on Slot B, all 5 UFS LUNs (`sda`–`sde`) and all 103 partitions (`108` UFS sysfs block nodes total, including `38` Slot-A partitions, `9/9` modem NV partitions, `5/5` present UWB/NFC calibration partitions, and `13` backup partitions) were verified `ro=1` before and after every probe (zero NV writes). Earlier `v73` mainline (`7.3.0-rc6-omamobile-push1-ge69bee18cf7c`) also booted Slot B on Kodiak B0 with read-only UFS Hibern8 + GPT scan. Offline on `linux-omamobile` local staging branch `malibu-tier3-ufs` (based on `malibu-tier2-usb2`, both local staging branches not yet published on GitHub), the clean extraction stripped of earlier bring-up diagnostic hooks compiled with `ARCH=arm64 LLVM=1 W=1` (`0` errors, `0` warnings) and passed schema checks (`dt_binding_check`, `CHECK_DTBS=y W=1`) on local staging branch `malibu-tier5-peripherals`.

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue hardware probes (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`, `BRINGUP-NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier3-ufs`, `malibu-tier5-peripherals` — not yet published on GitHub)

---

## 1. Facts with evidence

| What | Value | Source |
| --- | --- | --- |
| Controller & media | `ufs@3c2d0000`, 512 GB Micron UFS 4.1 | `B1/stock DTB`, `NOTES.md` [V] |
| SCSI disks & partitions | `5` UFS disks (`sda`, `sdb`, `sdc`, `sdd`, `sde`), `103` partitions (`108` UFS nodes in `/sys/class/block/`), plus `32` virtual nodes (`loop0..15`, `ram0..15`) = `140` total block nodes | `D1/live sysfs` (`ls /sys/class/block/`) [V] |
| GPT naming in sysfs | Partition names live in `/sys/class/block/sdX<N>/uevent` as `PARTNAME=<name>`, not as `/sys/class/block/<PARTNAME>/ro` | `D1/live sysfs` [V] |
| Slot B & `userdata` mapping | All on `sda`: `boot_b` (`sda23`), `init_boot_b` (`sda24`), `vendor_boot_b` (`sda25`), `vendor_kernel_boot_b` (`sda26`), `dtbo_b` (`sda27`), `userdata` (`sda42`) | `B1/BRINGUP-NOTES.md` [V] |
| Slot A partition count | `38` Slot-A partitions, all verified `ro=1` | `D1/live sysfs` (`/sys/class/block/sd*/{ro,uevent}`) [V] |
| Calibration / NV partitions | `13` critical partitions backed up with SHA-256 (`persist`, `nvdata`, `nvram`, `protect_f`, `protect_s`, `modemdp`, `modem_a`, `modem_b`, `devinfo`, `trusty_persist`, `trusty_userdata`, `metadata`, `mfg_data`); `9/9` modem NV partitions `ro=1`; `5/5` present UWB/NFC calibration partitions (`devinfo`, `mfg_data`, `nvdata`, `nvram`, `persist`) `ro=1` (`uwb_cal` absent in Stock-D1 GPT); no classic `efs*` / `modem_userdata` nodes exist | `D1/live sysfs` (`/sys/class/block/sd*/{ro,uevent}`), `NOTES.md`, `BRINGUP-NOTES.md` [V] |
| `v73` mainline UFS check | Mainline `7.3.0-rc6-omamobile-push1-ge69bee18cf7c` booted Kodiak B0 Slot B (`NOTES.md` 2026-12-03): read-only UFS Hibern8, 42-partition GPT scan, `boot_b` read `ret=0` | `NOTES.md` [V] |
| Mainline Tier 3 driver & CPM | `ufs-malibu-{pltfrm,link,device,phy}.c` (`grizzly` + `kodiak` board match, GPIO/decouple/power sequence, M-PHY Hibern8 gating), `pinctrl-google-malibu-hsios.c`, `clk-google-malibu-cpm.c` (HSIO-S/UFS prep/core lazy domains, UFS clocks/reset, DA9189 rails/decouple), `malibu-ufs.dtsi` (`ufs0 = &ufs;`) | `L/malibu-tier3-ufs` (local staging branch) [V] |
| Mainline read-only host guard | `UFSHCD_QUIRK_READ_ONLY` + `UFSHCD_QUIRK_READ_ONLY_REF_CLK` in `ufshcd.c` / `sd.c`, `CONFIG_SCSI_UFS_MALIBU_READ_ONLY=y` (`read_only=1` module default) | `L/malibu-tier3-ufs` (local staging branch) [V] |
| Clean Tier 3 live boot | Stripped `malibu-tier3-ufs` (without earlier bring-up debug hooks) has compiled cleanly offline but has not yet booted Kodiak hardware | `L/malibu-tier3-ufs` [I — pending Gate U2] |

---

## 2. Design and options

1. **Shared Tensor G6 UFS driver (`ufs-malibu-*`) + `malibu-ufs.dtsi`:** `grizzly` and `kodiak` share the Tensor G6 UFS host, PHY, HSIO-S pinctrl, and CPM UFS power/clock/DA9189 rail sequences, so one driver and `malibu-ufs.dtsi` serve both boards via board match data and `ufs0 = &ufs;`.
2. **Defense-in-depth read-only enforcement:** In addition to the userspace PID 1 initramfs storage guard (`blockdev --setro`, whole-disk `/dev/sda` node removal, `UFS_RW` allowlist), `malibu-tier3-ufs` enforces read-only disks at the SCSI/UFS host layer (`CONFIG_SCSI_UFS_MALIBU_READ_ONLY=y` / `read_only=1` + `UFSHCD_QUIRK_READ_ONLY`). Even if an early initramfs fails to mask a disk node, the kernel refuses UFS writes during bring-up.
3. **Strip diagnostic probes before upstreaming:** Upstream `malibu-tier3-ufs` drops all earlier bring-up trace hooks (`boot_b` byte/offset probes in `ufshcd.c`, `pmdomain/core.c` hooks, `scsi/sd.c` diag hooks, `LPCM8` PSM tracers) while keeping `prepare_link_startup`, `UFSHCD_QUIRK_READ_ONLY_REF_CLK`, and `UFSHCD_QUIRK_READ_ONLY`.
4. **Userspace guard node limits & `PARTNAME` lookup:** Kodiak exposes `140` `/sys/class/block/` nodes (`108` UFS + `32` `loop*`/`ram*`) and omits `uwb_cal` from Stock-D1 GPT. Any host/phone guard or probe must resolve GPT names from `sdX<N>/uevent` `PARTNAME=`, filter virtual `loop*`/`ram*` nodes separately from UFS LUN checks, and keep `MAX_UFS_NODES >= 512` (never 128).

---

## 3. What was built (local staging branch on `linux-omamobile`, not yet published on GitHub)

### `linux-omamobile` (`malibu-tier3-ufs`, based on `malibu-tier2-usb2` — local staging branches, not yet published on GitHub)

| Patch area | Subject | Scope |
| --- | --- | --- |
| Bindings | `dt-bindings: google: add Malibu UFS host, pinctrl, and CPM bindings` | `google,malibu-ufshc.yaml`, `google,malibu-hsios-ufs-pinctrl.yaml`, `google,malibu-cpm-io.yaml`, `google,malibu-cpm-io.h` |
| CPM | `clk: google: add Malibu CPM UFS domains, clocks, and rails` | HSIO-S/UFS prep/core lazy domains, UFS clocks/reset, DA9189 rails/decouple (`include/linux/malibu-cpm.h`) |
| Pinctrl | `pinctrl: google: add Malibu HSIO-S UFS pad support` | `pinctrl-google-malibu-hsios.c` |
| SCSI / UFS core | `scsi: ufs: core: add pre-link prep and read-only host/refclk guards` | `prepare_link_startup`, `UFSHCD_QUIRK_READ_ONLY_REF_CLK`, `UFSHCD_QUIRK_READ_ONLY` `ro=1` guard |
| UFS driver | `scsi: ufs: malibu: add shared Tensor G6 UFS host and PHY driver` | `ufs-malibu-{pltfrm,link,device,phy}.{c,h}`, `CONFIG_SCSI_UFS_MALIBU_READ_ONLY=y` / `read_only=1` |
| DTS | `arm64: dts: google: add shared Malibu UFS nodes and grizzly/kodiak wiring` | `malibu-ufs.dtsi`, `malibu.dtsi`, `malibu-grizzly.dts`, `malibu-kodiak.dts` (`ufs0 = &ufs;`) |

---

## 4. Risks

- **Unclean write to NV/calibration or Slot A:** Writing to any partition outside `UFS_RW` (`persist`, `nvdata`, `nvram`, `protect_f`, `protect_s`, `modemdp`, `modem_a/b`, `devinfo`, `trusty_*`, `mfg_data`, Slot A) can permanently lose radio/sensor calibration or break stock fallback. Keep `CONFIG_SCSI_UFS_MALIBU_READ_ONLY=y` during all Tier 3 bring-up and verify `ro=1` across all 108 UFS nodes before and after every boot.
- **Allowlist truncation (`MAX_UFS_NODES`):** Kodiak has `108` UFS block nodes (`140` total entries in `/sys/class/block/`). Any tool or guard capping scans at `<= 128` entries misses high-numbered partitions (`userdata` is `sda42`, total `sda..sde` partitions reach 103).
- **Hibern8 exit hang:** Enabling runtime PM / Hibern8 on an unverified link sequence can drop the UFS link on wake; test Hibern8 only from RAM-only initramfs (`omamobile.initramfs`), never over a mounted `userdata` root.
- **Bootloader slot-retry countdown:** Until `omamobile-boot-success` is explicitly approved for Kodiak, repeated Slot-B reboots consume ABL retries and fall back to Stock Slot A. Decline any stock recovery factory-reset prompt (it erases `userdata`).

---

## 5. Gated runbook

Ask the human before every flash or reboot (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate U0 — Read-only block & NV guard audit (completed on D1)

- **Commands:** Read `/sys/block/sd*/ro`, `/sys/class/block/sd*/ro`, and `grep '^PARTNAME=' /sys/class/block/sd*/uevent` (read-only sysfs inspection; filters virtual `loop*`/`ram*` nodes separately and writes nothing); verify `9/9` modem NV + `5/5` UWB/NFC calibration + `38` Slot-A partitions all report `ro=1`.
- **Expect/Pass:** `108/108` UFS nodes `ro=1`; `32` virtual `loop*`/`ram*` nodes excluded cleanly.
- **Stop if:** Any `sd*` whole disk or non-`UFS_RW` partition reports `ro != 1`.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate U1 — Offline compile, checkpatch & schema verification (completed)

- **Commands:** Build `malibu-tier3-ufs` with `ARCH=arm64 LLVM=1 W=1`, run `scripts/checkpatch.pl --strict --no-tree`, and verify `dt_binding_check` + `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` (on local staging branch `malibu-tier5-peripherals`).
- **Expect/Pass:** `0` compile errors/warnings on `ufs-malibu-*`, `ufshcd.o`, `sd.o`, `clk-google-malibu-cpm.o`, `pinctrl-google-malibu-hsios.o`, `malibu-kodiak.dtb`; `0` schema errors/warnings.
- **Stop if:** Any `W=1` compiler warning or DT schema error appears.
- **Rollback:** Fix commit on the local `malibu-tier3-ufs` staging branch before testing on hardware.
- **Risk:** None.

### Gate U2 — First clean `malibu-tier3-ufs` RAM-only boot (`read_only=1`)

- **Commands:** RAM-boot (`fastboot boot` or Slot-B rescue with `omamobile.initramfs`, zero `userdata` mount) the stripped `malibu-tier3-ufs` kernel + `malibu-kodiak.dtb` (`CONFIG_SCSI_UFS_MALIBU_READ_ONLY=y`); stream `/dev/kmsg`, check `/sys/block/sd*/ro`, resolve `PARTNAME=` across `sda`–`sde`, and read 1 block from `boot_b` via `dd iflag=direct status=none | wc -c`.
- **Expect/Pass:** UFS link probes cleanly with zero `ufshcd_err_handler` / UIC errors; all `5` LUNs and `103` partitions (`108` UFS nodes) enumerate with `ro=1`; `boot_b` direct read returns 4096 bytes (`ret=0`).
- **Stop if:** Any UFS node reports `ro != 1`, UIC error/link failure occurs, or `sda`–`sde` partition count mismatches `103`.
- **Rollback:** `fastboot --set-active=a` (or reboot to known-good Slot B rescue image); nothing on UFS can be written with `read_only=1`.
- **Risk:** Medium (first hardware run of stripped Tier 3 extraction).

### Gate U3 — Read-only M-PHY Hibern8 cycle test (RAM-only initramfs)

- **Commands:** From the Gate U2 `omamobile.initramfs` RAM-only boot (with `/dev/kmsg` streaming and a detached watchdog fallback), inspect `rpm_lvl` / `spm_lvl` / device W-LUN `power/control`, toggle runtime PM on `sda`–`sde` across 10 idle/read cycles (`dd iflag=direct` on `boot_b`), and re-verify `ro=1` on all 108 UFS nodes after each cycle.
- **Expect/Pass:** 10/10 cycles suspend and resume with `dd` succeeding, zero UIC errors/resets, and `108/108` `ro=1` preserved after every cycle.
- **Stop if:** Any `ro` flag changes, any `ufshcd_err_handler` fires, or link fails to exit Hibern8.
- **Rollback:** Set `power/control` back to `on` or reboot; nothing persists in RAM mode.
- **Risk:** Medium.

### Gate U4 — Future guarded `UFS_RW` enablement for `userdata` / Slot B (deferred; requires human sign-off)

- **Commands:** Only after Gate U2–U3 pass on both `kodiak` A0 and B0 and full NV backup is verified: confirm `device/kodiak/device.conf` `UFS_RW` matches GPT names (`boot_b init_boot_b vendor_boot_b vendor_kernel_boot_b dtbo_b userdata`), keep `read_only=0` strictly scoped to the initramfs allowlist, and verify Slot A + all 13 NV/calibration partitions stay `ro=1` under Arch root.
- **Expect/Pass:** Only `UFS_RW` partitions are writable (`ro=0`); `/dev/sda` whole-disk node removed; all 38 Slot-A partitions and 13 calibration partitions remain `ro=1`.
- **Stop if:** Any non-allowlisted partition is writable (`reboot-to bootloader` immediately).
- **Rollback:** Revert to `CONFIG_SCSI_UFS_MALIBU_READ_ONLY=y` or `fastboot --set-active=a`.
- **Risk:** High if guard misconfigured; gated behind separate human approval.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-03 (`7.3.0-rc6-omamobile-push1-ge69bee18cf7c`, Slot B B0):** Read-only 512 GB Micron UFS 4.1 Hibern8 + 42-partition GPT scan + `boot_b` `ret=0` verified (`NOTES.md`).
- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Slot B):** Read-only `/sys/class/block/sd*/ro` and `/sys/class/block/sd*/uevent` (`PARTNAME=`) checks (writes nothing) verified `108/108` UFS nodes (`sda`–`sde`, `38` Slot-A partitions, `9/9` modem NV partitions, `5/5` present UWB/NFC calibration partitions) stayed `ro=1` before and after all hardware probes with zero NV writes; `32` virtual `loop*`/`ram*` nodes tracked separately (`140` total `/sys/class/block/` entries).
- **2026-12-05 (Offline compile & schema check, local staging branch `malibu-tier3-ufs`, not yet published on GitHub):** `ARCH=arm64 LLVM=1 W=1` `0` errors/`0` warnings across all Tier 1–3 targets and `google/malibu-kodiak.dtb`; `checkpatch.pl --strict --no-tree` `0` errors/warnings on bindings, core `ro=1` guard, and `ufs-malibu-*` (`1` check on CPM `apply_uV`, `1` `ENOTSUPP`/3 checks on HSIO-S pinctrl); schema checks passed on local staging branch `malibu-tier5-peripherals`.

### 6.2 Open questions

1. Does the clean stripped `malibu-tier3-ufs` (local staging branch) bring up all 5 LUNs and pass Gate U2 + U3 cleanly on both Kodiak `A0` (`0x06:0:0:0`) and `B0` (`0x06:1:0:0`)?
2. Is `uwb_cal` absent across all Kodiak GPT revisions, or present only on specific factory builds?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (author sign-off pending).

- `[V]` **Read-only UFS on M/:** `ufs-malibu` + `pinctrl-google-malibu-hsios` + `UFSHCD_QUIRK_READ_ONLY` and `UFSHCD_QUIRK_READ_ONLY_REF_CLK` keep `sda`..`sdd` (and all partitions) `ro=1` across boot and `s2idle` cycles.
- `[V]` **`s2idle` and shutdown teardown:** `ufs-malibu` link quiesce/`HsioSUfsPrep` across `s2idle` and hardware-only `shutdown` teardown (avoiding `free_percpu()` oopses on `reboot-to bootloader`) hold across repeated sleep/reboot cycles. During `suspend_noirq`, the driver still logs a `-110` refclk warning that does not stop the rail from collapsing.
- `[C]` **Draft PRs:** `omamobile/linux-omamobile#398` (`ufs-malibu` host/PHY, HSIO-S pinctrl, RO guards, PWM-G1/no-AH8, `s2idle` quiesce, and shutdown fix), paired with `#397` (`malibu-cpm`) and `#358` (`ufshcd_parse_dev_ref_clk_freq` export); unmerged, human DCO pending.
- `[U]` The link stays at `PWM-G1` with auto-hibern8 disabled (`UFSHCD_QUIRK_BROKEN_AUTO_HIBERN8`), and persistent `UFS_RW` `userdata` boot on Slot B remains `[U]`.

### Mainline 7.3 follow-up (2026-12-15)

- `[V]` **`HsioSUfsPrep` RO cold-probe & `s2idle` preflight (M/):** `ufs-malibu` (`read_only=Y`, `UFSHCD_QUIRK_READ_ONLY`, `gate_deep_h8` absent) settled `HsioSUfsPrep` in `934`–`944 us` on cold fastboot boots, `638 us` on `rmmod`/`insmod`, and `631`/`625 us` across `unbind`/`bind`, holding `107` `sd*/ro=1` nodes and `0` write IOs across `4` `s2idle` cycles (`3/0` + `1/0`, `0` `0x8c23` CPM panics, `0` `0xa0000000` errors, `deep_h8` CCF `[enable, prepare]=[1, 1]` preserved).
- `[U]` Human-attended true power-off (`0xc00c`) cold boots (`>=3` cycles with CPM reboot-reason readback) and persistent `userdata` RW remain `[U]`.

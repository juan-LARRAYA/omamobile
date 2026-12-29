<!-- SPDX-License-Identifier: MIT -->
# Pixel 11 Pro XL (kodiak)

Tracking issue: https://github.com/omamobile/omamobile/issues/199

## Verified Stock-D1 + M1/G7/G8 bringup findings (2026-12-03 / 2026-12-04)

- `[V]` **2026-12-03 — Stock D1 (`CP4A.261105.040.D1`) DTB & DTBO:** `vendor_kernel_boot.img` carries two separate base DTBs with `/soc_compatible` `A0` (`0x06:0:0:0`) and `B0` (`0x06:1:0:0`); a second retail unit (originally `CD1A.260905.001.A1`, updated to `CP4A.261105.040.D1`) reports `B0`. `dtbo.img` carries two `kodiak` (`board_id=0x80406`) overlays: entry `37` (`board_rev=0x10000`, `google,malibu-kodiak`) and entry `48` (`board_rev=0x10001`, `google,malibu-kodiak_2`).
- `[V]` **2026-12-03 — Dual-slot D1 sync & fresh read-only NV backup (G3):** Both slots were synced to `CP4A.261105.040.D1` (`spacecraft-17.4-16729013` on both slots A and B), then Slot B booted a Stock-D1 read-only NV-rescue RAM image (all 108 UFS disk/partition nodes kernel-locked `ro=1`) to pull a fresh read-only `dd` backup of all 13 calibration/recovery partitions (`persist`, `nvdata`, `nvram`, `protect_f`, `protect_s`, `modemdp`, `modem_a`, `modem_b`, `devinfo`, `trusty_persist`, `trusty_userdata`, `metadata`, `mfg_data`) with SHA-256 verification on the phone and across two independent host disks.
- `[V]` **2026-12-03 — Mainline `v73` (`7.3.0-rc6-omamobile-push1-ge69bee18cf7c`) on Slot B (M1/G7/G8):** Written to Slot B via `fastboot flash` of the five Slot-B images (`boot_b`, `dtbo_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`) plus `fastboot set_active b`; `userdata` was not flashed. The booted mainline DTB carried only `/soc_compatible/B0` (`0x06:1:0:0`), and ABL accepted it on this retail B0 unit (`device.conf` lists `b0:0x06:1:0:0` alone until an A0 unit is booted). Verified USB gadget (`1d6b:0104`, NCM + CDC-ACM) and SSH (M1), read-only 512 GB Micron UFS 4.1 Hibern8/42-partition GPT scan + `boot_b` `ret=0` (G7), and read-only tmpfs `/dev/loop0` Omarchy `systemd` PID 1 + OpenSSH handoff (G8).
- `[V]` **2026-12-04 — Stock-D1 peripheral RAM bring-up:** Slot B then booted a Stock-D1 kernel + RAM-overlay image set (same five `*_b` partitions via `fastboot flash` + `fastboot set_active b`, all 108 UFS nodes + `loop0` kept `ro=1`, Slot A untouched); detailed subsystem, bus, GPIO, and LWIS findings are recorded in [`BRINGUP-NOTES.md`](BRINGUP-NOTES.md).

## Stock facts (build CD1A.260905.001.B1 baseline)

- Model: Pixel 11 Pro XL (`adb shell getprop ro.product.model`)
- Codename: kodiak (`adb shell getprop ro.product.device`)
- SoC: Tensor G6 / platform malibu (`adb shell getprop ro.boot.hardware.platform`, `ro.soc.model`)
- Root compatible: `google,mbu` (stock DTB from `vendor_kernel_boot.img`)
- `/soc_compatible` node in `CD1A.260905.001.B1`'s DTB had one child:
  - A0: product_id=0x06, major=0x00, minor=0x00, pkg_mode=0x00 (no `/soc_id`; see `CP4A.261105.040.D1` above for separate `B0` DTB)
- GPU: PowerVR (`adb shell getprop ro.hardware.egl` / `ro.hardware.vulkan`)
- RAM: 16 GB Samsung LPDDR5 (`adb shell getprop ro.boot.hardware.ddr`)
- Storage: 512 GB Micron UFS 4.1
- Build: CD1A.260905.001.B1 (`adb shell getprop ro.build.id`)
- Bootloader (`CD1A.260905.001.B1` baseline): spacecraft-17.4-16238327 on both slots (`fastboot getvar version-bootloader`, confirmed with `--set-active=b`; updated to `spacecraft-17.4-16729013` on both slots under `CP4A.261105.040.D1` above)
- Kernel: 6.12.69-android16-6-g5c5f2fea42dd-ab15835541-4k (`adb shell uname -a`)
- CPU: 6× 0xd8b (rev 1) + 1× 0xd8c (rev 0) (`/proc/cpuinfo`)
- Boot image header: v4 (`unpack_bootimg` on `init_boot.img` and `boot.img`)
- OS version: 17.0.0 (`unpack_bootimg --boot_img init_boot.img`)
- OS patch level: 2026-09 (`unpack_bootimg --boot_img init_boot.img`)
- Page size: 0x800 (`unpack_bootimg --boot_img vendor_boot.img`)
- DTB: in `vendor_kernel_boot.img` (decompiled to confirm nodes)
- Display: Verisilicon DC9x00 DPU + MIPI DSI2 (stock DTB)
- dtbo_idx: 37 (`adb shell getprop ro.boot.dtbo_idx`)
- DTBO entry 37: id=0x80406 rev=0x10000 (`mkdtboimg dump` on factory `dtbo.img`)
- AVB values: `avbtool info_image` on the factory `vbmeta.img` (from the official factory image for CD1A.260905.001.B1), plus `boot.img` and `init_boot.img`. Rollback index and security patch match the factory image; vbmeta chains boot (loc 2) and init_boot (loc 4). Same values present on slot B after the factory flash.
- Bootloader unlocked: yes
- Current confirmed bootable slots: both (factory flash + full OTA sideload)
- ABL still appends `console=null` (`adb shell cat /proc/cmdline`)

## Slots

- OrangeFox was installed via the AIO installer (`install-desktop.sh`) after the factory flash and OTA sideload, and before the calibration backup.
- Flash output not kept; the installer was set to slot b only.
- The installer replaced only the recovery part of `vendor_boot` on slot B. Slot A remains stock.
- The installer dropped the AVB footer from slot B’s vendor_boot (grown ramdisk + old footer would overflow the partition). Slot B’s vendor_boot currently has no AVB footer.
- It did not write `vbmeta`, `boot`, or `init_boot`.
- No plan to restore stock `vendor_boot` on slot A (it was never changed).

## Partition and AVB sources

- Partition sizes: `fastboot getvar partition-size:boot_b`, `partition-size:init_boot_b`, etc.
- Partition names and by-name → block mapping: from recovery (sysfs/by-name)
- AVB values: see Stock facts above (factory `vbmeta.img`)

## Hardware from stock DTB (CD1A.260905.001.B1 vendor_kernel_boot)

- Root compatible: `google,mbu` (no `soc_id`)
- `/soc_compatible` → A0 (`CD1A.260905.001.B1`; see Stock facts above)
- Watchdogs: `google,wdt` @ 0x200c4000 and 0x200c5000
- UARTs: `goog,goog-dw-apb-uart` (uart0–10, serial0/1)
- Display subsystem: `verisilicon,display-subsystem` + `verisilicon,dc9x00` DPU
- MIPI DSI2 hosts present
- UFS controller present (`ufs@3c2d0000`)
- Edge TPU: `google,edgetpu-malibu`
- AoC: `google,aoc`
- PMIC: `google,da9188mfd`
- GPU: PowerVR (no Mali nodes)
- reserved-memory: includes `xhci_dma*`, `nvmem`, `boot_metadata`

## Display and battery

- Physical resolution: 1344×2992
- Logical resolution: 1080×2404 @ 120 Hz, density 390
- LCD density: 480
- HDR: supported (types 2/3/4), max luminance 1000
- Battery: Li-ion, charge_full ~5265 mAh

## Status

- **2026-11-01 (`CD1A.260905.001.B1` unit):** Stock facts collected and both slots restored to factory. On 2026-11-01 OrangeFox’s recovery replaced slot B’s vendor_boot (stock copy saved by the installer at backup/20261101-151204/vendor_boot_b before the rebuild).
Device descriptor added in `device/kodiak/device.conf`.  
Critical calibration partitions backed up off-device with SHA-256 checksums (persist, modem_a/b, nvdata, nvram, devinfo, trusty_userdata). Taken from OrangeFox recovery on slot B (contents at that time; recovery may have mounted persist/metadata). Not a clean stock baseline.
- **2026-12-03 / 2026-12-04 (`CP4A.261105.040.D1` B0 unit):** Slot A holds untouched stock `CP4A.261105.040.D1` and bootloader `spacecraft-17.4-16729013` on both slots A and B. A fresh read-only backup of all 13 calibration/recovery partitions was taken from the Slot-B Stock-D1 NV-rescue RAM boot after the D1 update (`ro=1` across all 108 UFS nodes). Slot B subsequently booted the five `fastboot flash *_b` images for mainline `v73` M1/G7/G8 (read-only tmpfs `/dev/loop0` Omarchy root, `userdata` untouched) and the Stock-D1 RAM-overlay bring-up session (`BRINGUP-NOTES.md`).

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (`#357`–`#398`, author sign-off pending) or on fork-only display/DTS branches (`kodiak-malibu-display-first-light`, `kodiak-malibu-dts-c97`).

- `[V]` **Boot and storage (M/):** the mainline kernel boots from Slot B with USB gadget SSH, read-only UFS (`sda`..`sdd` `ro=1`, `loop*` images `ro=1`), Sway 1.12 on `DSI-1` (`1344x2992@120`), Wi-Fi, Bluetooth, touch, haptics, AoC audio, RTC wake and `s2idle` have each been exercised on this kernel, most of them together in one boot, and `49de024.pcie` (`pcie0`) enumerated its root port (`0000:00:00.0`, `1ae0:c001`) via runtime overlay. Per-subsystem details are in [`CONNECTIVITY-PLAN.md`](CONNECTIVITY-PLAN.md), [`TOUCH-HAPTICS-PLAN.md`](TOUCH-HAPTICS-PLAN.md), [`AUDIO-PLAN.md`](AUDIO-PLAN.md), [`SUSPEND-PLAN.md`](SUSPEND-PLAN.md), [`POWER-PLAN.md`](POWER-PLAN.md), [`UFS-PLAN.md`](UFS-PLAN.md), [`USB-C-PLAN.md`](USB-C-PLAN.md), [`MODEM-PLAN.md`](MODEM-PLAN.md) and [`WAYDROID-PLAN.md`](WAYDROID-PLAN.md); the display work and Sway session proposal are tracked in [`DISPLAY-PLAN.md`](DISPLAY-PLAN.md) (#1292/#1318).
- `[U]` **Not yet measured on M/:** unplugged multi-hour battery drain, native cellular (`pci14c3,0900` modem endpoint), the camera, fingerprint, Waydroid container execution, and automatic Bluetooth headset reconnect across `s2idle` wake (A2DP playback and HFP mic capture were tested manually on paired Bluetooth headphones).
- `[U]` **Display density in `omamobile-shell`:** the OWL phone helper lists `kodiak` at `487` dpi (`1344x2992`), which has no cited source: no panel size is recorded in these notes, and the Pixel 8 Pro with the same resolution is listed at `489`. (The `LCD density: 480` and `density 390` above are Android density buckets, not the physical dpi.) Read the panel's physical size on the phone (the stock panel node's size, or the connector's EDID/size in `/sys/class/drm/`) before anything relies on `487`.
- `[C]` **Board revision name:** stock's second board revision is `google,malibu-kodiak_2` (`dtbo.img` entry `48`, above). The OWL phone helper's `boardFrom()` takes everything after the first `-` of the board's first compatible as the codename, so it would report `kodiak_2` (and find no entry in `BOARDS`) if our device tree ever carried that name. That only matters then; the lookup is unchanged.

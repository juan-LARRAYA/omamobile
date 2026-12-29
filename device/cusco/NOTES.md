<!-- SPDX-License-Identifier: MIT -->
# Motorola Edge 50 Fusion (cusco) bring-up notes

Notes from one retail Motorola Edge 50 Fusion, newest first: bring-up from RAM
up to the modem, and before it the stock facts read over adb
without root. No partition has been flashed. Unlocking the bootloader wiped
`userdata`, as it always does. Captures (`getprop`, the partition map,
`/proc`, `lsmod`) stay off the repository; the facts from them are quoted
here, without serial numbers, the IMEI or MAC addresses.

[V] = read from the phone or from source. [I] = inference, still to check.

## 2026-12-24 to 26: from USB to the modem, all from RAM

Everything below ran from RAM with `fastboot boot`. No partition was written.
After each session the phone went back to stock Android on slot A. Plans:
[GPU](GPU-PLAN.md), [display](DISPLAY-PLAN.md), [battery](BATTERY-PLAN.md),
[Wi-Fi](WIFI-PLAN.md), [Bluetooth](BLUETOOTH-PLAN.md),
[haptics and torch](HAPTICS-TORCH-PLAN.md), [power and thermal](THERMAL-PLAN.md),
[CPU idle and UFS power](POWER-PLAN.md),
[USB-C and charging](USB-C-PLAN.md), [suspend](SUSPEND-PLAN.md),
[sensors](SENSORS-PLAN.md), [audio](AUDIO-PLAN.md), [NFC](NFC-PLAN.md),
[modem and GNSS](MODEM-PLAN.md).

| Part | State |
| --- | --- |
| USB 2.0 | works: a shell over USB. Leave `dma-coherent` out, or DWC3 only reports `unknown endpoint event 0` |
| Keys | power, volume up and volume down work |
| UFS | read only, with a kernel that refuses writes: 6 LUNs, 96 partitions, 395 MB at 740 MB/s. The board leaves it disabled |
| Touch | GT9916 on SPI: four corners, swipes and two fingers |
| SMMU | on for USB, SPI and GPI |
| CPU speed | 691-1804 and 691-2208 MHz from the EPSS factory table |
| GPU | Adreno 710, 295-600 MHz |
| Display | 1080x2400 at 120 Hz, brightness, DPMS |
| Battery | level, voltage, current, temperature and state, read through the ADSP, at 94 to 100 % |
| USB-C | the port reports its partner and role; USB comes back after the cable is unplugged |
| Charging | testing: a 5 V charge ends by itself at 100 % and replug works 5 of 5; the ADSP controls it. Fast charging, the host role and a hot or cold battery are not tested |
| Wi-Fi | WCN3990 on its own processor, the WPSS, with the modem off: scans, connects, as fast as Android on the same 2.4 GHz network |
| Bluetooth | the same chip, over a UART: scans, also during a Wi-Fi scan, pairs and plays A2DP audio. Needs the WPSS running and the linux-firmware files |
| Haptics | the PM7250B motor, capped at the stock 2.9 V; feedbackd drives it |
| Torch | the tile of the desktop turns it on and off; 300 mA in total, half of stock |
| Thermal | 18 zones; heat slows the CPU and the GPU down from 85 C, held at 88 C under load |
| Idle | the CPUs and the UFS sleep: 1532 to 909 mW with the cable out and the screen on |
| Suspend | s2idle: sleeps and wakes on Power, 6 of 6, 3 of them with the display, touch and battery loaded. Deep sleep is not tested; Linux picks it by default, so boot with `mem_sleep_default=s2idle` |
| Sensors | accelerometer, gyroscope, compass, light and proximity, through the ADSP; the screen rotates by itself |
| Audio | testing: both speakers, the earpiece mode and both microphones work. There is no speaker protection, so the driver caps the volume at -30 dB. Wired headphones are not described |
| GNSS | a position after 81 s from a cold start near open sky, 4 to 10 m of estimated error. Not connected to the desktop yet |
| NFC | detects a card |
| Modem | testing: starts and answers with the radio off. No calls, SMS or data yet |
| Cameras | not started |
| Omamobile | the desktop runs from RAM, drawn by the GPU |

- [V] The panel is the Tianma one, `tm_vtdr6115`.
- [V] **Do not touch GPIOs 0-3, 18-21 and 38.** The stock overlay reserves
  them. An image without 18-21 on the list restarted before USB came up.
- [V] The touch supply, L28B, runs at 3.0 V, as the stock driver asks. The
  bootloader leaves it at 3.304 V.
- [V] Touch coordinates are in sixteenths of a pixel, 17280 x 38400.
- [V] Without the SMMU, long SPI transfers with DMA restart the phone.
- [V] The UFS PHY has V4 common and PCS blocks with V5 lanes. The tables of
  SC7280 would write to the wrong registers.
- [V] `boot_a`, `dtbo_a`, `recovery_a` and `vendor_boot_a`, read from Linux,
  match the hashes in `vbmeta_a`.
- [V] Load the second kernel away from `0x82a00000`, the Wi-Fi firmware's
  region: `kexec --mem-min=0xc0000000`.
- [V] USB only comes back after the cable is unplugged when the Type-C port is
  described and the USB block may suspend ([plan](BATTERY-PLAN.md)).
- [V] Starting the ADSP for the battery drops USB until a script changes the
  USB role.
- [V] Bluetooth does not wake up after idle with the firmware from the phone. It
  does with the one of linux-firmware ([plan](BLUETOOTH-PLAN.md)).
- [V] The mainline vibrator driver goes over the stock voltage at full strength. Our
  branch adds a limit ([plan](HAPTICS-TORCH-PLAN.md)).
- [V] Without `CONFIG_NVMEM_QCOM_QFPROM` the kernel silently drops the temperature
  driver. The images from the last battery one to the haptics one had no
  thermal protection
  ([plan](THERMAL-PLAN.md)).
- [V] The UFS needs its SMMU stream, `0x20`. An image without it hung ([plan](POWER-PLAN.md)).
- [V] A hand-picked desktop image needs `socat`: it is on Omarchy's package list, but
  no package depends on it. Without it the volume indicator never shows and Power
  fails to turn the screen off.
- [V] The modem reads its radio configuration from `fsg_a` through `tqftpserv`, on a path
  that server does not know yet ([plan](MODEM-PLAN.md)).

The kernel work is in twelve stacked branches of dev-jackson/linux-omamobile:
[board](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/01-board),
[GPU](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/02-gpu),
[display](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/03-display),
[battery](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/04-battery),
[Wi-Fi](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/05-wifi),
[Bluetooth](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/06-bluetooth),
[haptics and torch](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/07-haptics-torch),
[suspend](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/08-suspend),
[sensors](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/09-sensors),
[audio](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/10-audio),
[NFC](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/11-nfc) and
[modem](https://github.com/dev-jackson/linux-omamobile/tree/cusco-pr/12-modem).
The board branch is signed off and has its own pull request,
[linux-omamobile#483](https://github.com/omamobile/linux-omamobile/pull/483), with no
`dtbs_check` warning. The others are for reading and testing until it lands.

## 2026-12-24: RAM-only first light

Linux `7.3.0-rc6-cusco-m1+` ran from RAM with `fastboot boot`: 8 of 8 CPUs,
`MemTotal` 7480288 kB, a text console on the panel and our own init. How to
build and repeat it: [BRINGUP-M1.md](BRINGUP-M1.md). Everything below was read
from video of the screen, because there is no USB or serial log yet.

- [V] Motorola's unlock site accepted this phone (`cid` 0x0032, carrier
  `avaco`). After the unlock, stock Android started again from slot A.
- [V] `fastboot getvar all`: two slots, `_a` successful, `_b` neither
  successful nor unbootable with a retry count of 0. `max-download-size` is
  805306368.
- [V] The bootloader takes `fastboot boot` with a header v4 image that holds
  only a kernel. That kernel starts on the bootloader's own device tree, so
  the image has two stages: the first copies the live memory map into our
  device tree and starts the second with `kexec`.
- [V] The framebuffer the bootloader leaves at `0xb8000000` works as a
  `simple-framebuffer`: 1080x2400, stride 4320, `a8r8g8b8`.
- [V] **Leave the `qcom,kpss-wdt` watchdog at `0x17410000` off.** With the node
  on, `qcom_wdt_probe` took a synchronous external abort and the kernel
  panicked. [I] The hypervisor keeps those registers: the stock device tree
  has Gunyah nodes. `CONFIG_GUNYAH_WATCHDOG` is the next thing to try.
- [V] Nothing fed a watchdog, and the phone stayed up for the 60 s of
  `panic=60`, then for the five minutes of the successful boot.
- [V] `simpledrm` does not show a panic: its text reaches the screen from a
  worker, which stops. The screen froze right after `Console: switching to
  colour frame buffer device`, and the same kernel hid a forced panic in QEMU
  too. `CONFIG_FB_SIMPLE` draws directly and showed the whole trace.
- [V] The images have no SCSI, UFS, MMC, NVMe, ATA or MTD driver, and init
  counted 0 disks.

| Boot | Change | Result |
| --- | --- | --- |
| 1 | `simpledrm`, watchdog node on | text, then a frozen screen; restarted after about 10 s |
| 2 | `FB_SIMPLE`, `panic=60` | the watchdog abort, readable; restarted after 60 s |
| 3 | watchdog node `reserved` | init ran and counted down from 300 s |

After each boot the phone went back to stock Android on slot A by itself.

## 2026-12-24: stock facts (read-only, adb, no root)

The phone was on stock Android 14 with a locked bootloader, booted from slot
A. No device tree, `dmesg` or memory map was taken: those need root or a
booted kernel.

- [V] Model XT2429-1 (`ro.boot.hardware.sku`), device `cusco`
  (`ro.product.device`), hardware revision `pvt`.
- [V] SoC: `SM6450` (`ro.soc.model`), platform `parrot`
  (`ro.board.platform`), `soc_id` 537.
- [V] CPU: 8 cores, four `0xd05` (Cortex-A55) and four `0xd41` (Cortex-A78).
- [V] RAM: `MemTotal` 7640844 kB (an 8 GB phone).
- [V] GPU: Adreno 710 (`gpu_model` reads `Adreno710v1`).
- [V] Build `U2UU34.40-108-3`, security patch 2024-08-01. Stock kernel
  5.10.198 (`android12-9`).
- [V] Boot state: `flash.locked` 1, `verifiedbootstate` green, `veritymode`
  enforcing, AVB 1.2. **The bootloader is locked.** Unlocking it wipes
  `userdata`; the owner decides that. Nothing has been unlocked.
- [V] A/B with virtual A/B and dynamic partitions (`super`). First API level
  34, board first API level 31.
- [V] UFS host `1d84000.ufshc`, USB controller `a600000.dwc3`.
- [V] `ro.boot.dtb_idx` 0, `ro.boot.dtbo_idx` 0.
- [V] Encryption: file-based.
- [V] Display: 1080x2400 at 60, 90 and 120 Hz.
- [V] Loaded or shipped vendor modules include `goodix_brl_mmi` (touch),
  `aw882xx_dlkm`, `wcd937x_dlkm` and `wcd938x_dlkm` (audio),
  `qca_cld3_adrastea` with `icnss2` (Wi-Fi) and `st21nfc` (NFC).

### Partitions

Read from `/dev/block/by-name`. This bootloader's `getvar all` lists no
partition sizes.

| LUN | Holds |
| --- | --- |
| `sda` | `ddr`, `hw` |
| `sdb`, `sdc` | `xbl`, `xbl_config`, `shrm` (one LUN per slot), `apdp`, `apdpb` |
| `sdd` | slot A: `boot_a`, `init_boot_a`, `vendor_boot_a`, `dtbo_a`, `recovery_a`, `vbmeta_a`, `abl_a`, `modem_a`, `fsg_a` and the rest of the slotted firmware |
| `sdf` | slot B: the same set, `boot_b` included |
| `sde` | `userdata`, `super`, `metadata`, `misc`, `persist`, `modemst1`, `modemst2`, `fsc`, `devinfo`, `frp`, `utags` and others |

What this means for the port:

- **`boot_b` and `userdata` are on different LUNs, and neither is `sda`.** The
  guard's `UFS_RW_LUNS` would have to name `sde` and `sdf`. `sde` also holds
  `persist`, `modemst*` and `devinfo`, so the guard has to be shown to keep
  those read-only here before any storage write.
- [V] The shared init looks for `userdata` only under `/sys/block/sda`
  (`initramfs/init`, the hand-over to Arch), so it would not find this
  phone's root on `sde`. `UFS_RW_LUNS` covers the guard, not that lookup. It
  has to change before an install, not before a RAM-only first light.
- **`userdata` has no slot suffix.** Installing there erases Android's data,
  though stock's slot A partitions stay.
- Slot flags live in the GPT on Qualcomm A/B phones. This phone has no
  CONTRIBUTING.md §3.1 entry, so nothing marks slot B.

## Sources for a device tree

Motorola publishes GPL sources. In `MotorolaMobilityLLC/kernel-devicetree`,
tag `MMI-U2UU34.40-24-7` (same series as this phone's build, but older):

- [V] `qcom/parrot.dtsi` describes the SoC, and `qcom/parrot-cusco-*` the
  board: touch, charger, fingerprint, NFC, sensors, thermal and the Wi-Fi
  antenna switch.
- [V] `parrot-cusco-evb-overlay.dts` has `qcom,msm-id = <537 0x10000>`. The
  537 matches this phone's `soc_id`.
- [V] Touch: `goodix,gt9916` on SPI (`qupv3_se9_spi`), reset on GPIO 131,
  interrupt on GPIO 65, I/O supply enable on GPIO 126, `avdd` from L28B.
- [V] The touch node names two panels, `tm_vtdr6115` and `csot_vtdr6115`.
  This phone has the first one.

### cusco and cuscoi

The same marketing name covers a second board, `cuscoi`. In that tag:

- [V] Both boards include the same `parrot-cusco-common-overlay.dtsi`, and
  their touchscreen files are identical.
- [V] Their top-level overlays differ only in the model and compatible names,
  `qcom,msm-id` (537 for cusco, 613 for cuscoi) and `qcom,board-id`
  (`<0x45 0x9000>` for cusco, `<0x44 0x9000>` for cuscoi).

So a cuscoi board description is a useful reference for this phone, but its
images carry the wrong IDs and firmware. They must not be flashed here.

## Kernel: what the tree already has

- [V] The published kernel has no `sm6450` or `parrot` device tree by name. A
  minimal one, enough for the first light, is on
  [dev-jackson/linux-omamobile `cusco-m1`](https://github.com/dev-jackson/linux-omamobile/tree/cusco-m1).
- [V] It has no `sm6450` clock or pin controller driver by name either. USB,
  storage and the rest of the SoC need them, or need to live with what the
  bootloader leaves on.
- [V] `sm4450.dtsi` is there. [I] It may be a useful starting point; its
  clocks, pins and interrupts have not been compared with parrot's.

## Plan

Following CONTRIBUTING.md §5:

1. Done: factory firmware for this variant kept as the way back. Its files
   match the checksums in its own `flashfile.xml`; a restore is not tested.
2. Done: a minimal device tree, the owner's unlock and a RAM-only first light.
3. Done, from RAM: USB, buttons, UFS read-only, touch, CPU speed, GPU and the
   display.
4. Done, from RAM: the battery and the Type-C port ([plan](BATTERY-PLAN.md)).
   Wi-Fi ([plan](WIFI-PLAN.md)), Bluetooth ([plan](BLUETOOTH-PLAN.md)), haptics and
   the torch ([plan](HAPTICS-TORCH-PLAN.md)), power and thermal control
   ([plan](THERMAL-PLAN.md)), CPU idle and UFS power ([plan](POWER-PLAN.md)), USB-C and
   5 V charging ([plan](USB-C-PLAN.md)), s2idle ([plan](SUSPEND-PLAN.md)), sensors
   ([plan](SENSORS-PLAN.md)), audio ([plan](AUDIO-PLAN.md)), NFC ([plan](NFC-PLAN.md)) and
   GNSS through the modem ([plan](MODEM-PLAN.md)) too. Next: cameras, then the
   fingerprint reader.
5. Done: a read-only copy of every partition except `userdata` and `ramdump`,
   checked against checksums taken on the phone. Restoring it is not tested.
   Still to do before any write: the storage guard for `sde` and `sdf`.
6. A CONTRIBUTING.md §3.1 entry, in its own pull request, before any slot B
   write.

<!-- SPDX-License-Identifier: MIT -->
# Samsung Galaxy Tab S6 Lite (2020 Wi-Fi, `gta4xlwifi`) bring-up notes

Stage 0: stock facts from one retail Samsung Galaxy Tab S6 Lite (2020 Wi-Fi,
`SM-P610`), read over adb without root, newest first. Nothing has been written
to the tablet, and the bootloader has not been unlocked. Raw captures
(`getprop`, the partition map, `/proc`, `dumpsys`, `/sys/class` listings) stay
off the repository, in `~/android/reference/gta4xlwifi-stock/`; only verified
facts are quoted here, with no serial numbers, MAC addresses, SSIDs or account
names.

## 2026-12-23: stock `boot.img` / `dtbo.img` IC verification (offline)

Decompiled `boot.img` (base `exynos9610` FDT) and `dtbo.img` (five board
revisions, `EUR OPEN 00` through `05A`) offline from the tablet's own
`P610XXS7FYD1` (`XAR`) factory image (stored privately outside the repository):

- **Touch / panel:** Himax `HX83102E` (`himax_ts@0`, `himax,hxcommon`,
  firmware `tsp_himax/hx83102e_gta4xl.fw`) on `spi6.0`.
- **S-Pen:** Wacom `W90xx` (`wacom@56`, `wacom,w90xx`, bootloader `0x09`) on
  `i2c-8`.
- **Audio:** Cirrus Logic `CS47L15` (`cirrus,cs47l15` over SPI on rev `05A`;
  `realtek,rt5665` disabled) + dual TI `TAS2562` (`ti,tas2562` on `i2c-7@0x4c`
  left / `0x4d` right).
- **Power:** Samsung `S2MPU09` main PMIC (`speedy@11a10000`), `S2MPB03`
  sub-PMIC (`i2c-3@0x56`), `SM5713` MFD (`i2c-1`: MUIC `0x25`, charger `0x49`,
  fuel gauge `0x71`) and `SM5713-USBPD` (`i2c-0@0x33`).
- **Connectivity / storage / cameras:** Samsung `SCSC WLBT` Wi-Fi/BT,
  `bcm4753` GNSS, `dwmmc2@13550000` microSD, `S5K4HA` (rear 8 MP) and `S5K5E9`
  (front 5 MP).

## 2026-12-23: stage 0 stock facts (read-only, adb, no root)

The tablet was on stock Android 13 with a locked bootloader and intact Knox
(`ro.boot.warranty_bit` 0). Captures ran as the adb shell user (uid 2000), so
`/sys/firmware/fdt`, `dmesg` and `/proc/iomem` were not readable yet; those
require root or a custom recovery/kernel boot.

- **Model / device:** `SM-P610` (`ro.product.model`, `ro.boot.em.model`),
  device `gta4xlwifi` (`ro.product.device`), product name `gta4xlwifixx`.
  *(Note: Samsung reused the "Galaxy Tab S6 Lite" name for three distinct
  hardware revisions: 2020 Exynos 9611 `SM-P610`/`SM-P615`, 2022 Snapdragon
  720G `SM-P613`/`SM-P619`, and 2024 Exynos 1280 `SM-P620`/`SM-P625`. This
  port targets only the 2020 Exynos 9611 Wi-Fi variant `SM-P610`.)*
- **SoC / platform:** Samsung `Exynos 9611` (`ro.soc.model`), board
  `exynos9611`, platform `universal9611`, arch `exynos9610` (4x Cortex-A73 +
  4x Cortex-A53, Mali-G72 MP3).
- **RAM:** 4 GB (`MemTotal` 3,797,336 kB).
- **Display:** `1200x2000` physical resolution at `240 dpi`
  (`wm size` / `wm density`; backlight sysfs `panel`).
- **Build:** Android 13 (`TP1A.220624.014`), PDA/bootloader `P610XXS7FYD1`
  (bootloader revision bit 7), security patch `2025-04-01`, vendor API level 29.
- **Stock kernel:** `4.14.113-27209537` (`aarch64`).
- **Boot state:** `ro.boot.flash.locked` 1, `ro.boot.verifiedbootstate` green,
  `ro.boot.warranty_bit` 0, `ro.crypto.state` encrypted,
  `sys.oem_unlock_allowed` 1 (OEM unlocking is permitted in developer options).
  Nothing has been unlocked or flashed.
- **Layout:** single-slot (non-A/B: `ro.boot.slot_suffix` and
  `ro.build.ab_update` are empty), dynamic partitions (`super`), Samsung S-BOOT
  with Download Mode (Heimdall/Odin), no fastboot.

### Storage and partitions

Read from `/proc/partitions` and `/dev/block/by-name`. Storage is **64 GB UFS**
(not eMMC), exposed across five LUNs (`sda` through `sde`):

| LUN | Size (1 KiB blocks) | Holds |
| --- | --- | --- |
| `sda` | 62,464,000 (~59.6 GiB) | 32 partitions: `efs` (`sda1`), `sec_efs` (`sda2`), `param` (`sda3`), `up_param` (`sda4`), `bota` (`sda5`), `keystorage` (`sda6`), `steady` (`sda7`), `uh` (`sda8`), `uhcfg` (`sda9`), `dtbo` (`sda10`, 8 MiB), `blcmd` (`sda11`), `boot` (`sda12`, 59 MiB), `recovery` (`sda13`, 67.8 MiB), `radio` (`sda14`, 70 MiB), `cp_debug` (`sda15`), `nad_refer` (`sda16`), `persistent` (`sda17`), `misc` (`sda18`), `keyrefuge` (`sda19`), `keydata` (`sda20`), `dqmdbg` (`sda21`), `vbmeta` (`sda22`), `vbmeta_samsung` (`sda23`), `metadata` (`sda24`), `super` (`sda25`, 6.1 GiB), `prism` (`sda26`), `optics` (`sda27`), `cache` (`sda28`), `omr` (`sda29`), `spu` (`sda30`), `nad_fw` (`sda31`), `userdata` (`sda32`, 52.2 GiB) |
| `sdb` | 4,096 (4 MiB) | raw LUN (bootloader / firmware) |
| `sdc` | 4,096 (4 MiB) | raw LUN (bootloader / firmware) |
| `sdd` | 8,192 (8 MiB) | `cpefs` (`sdd1`, 6 MiB) |
| `sde` | 8,192 (8 MiB) | raw LUN |

What this means for the port:

- **Single-slot Samsung boot chain:** there are no `_a`/`_b` slots and no
  `fastboot`. `device.conf` is guarded with `BOOT_METHOD=ram-only`,
  `BOOT_IMAGES=""` and `UFS_RW=""` so generic Omamobile image/flash/push/install
  commands refuse it.
- **Protected partitions:** `efs`, `sec_efs`, `cpefs`, `param`, `up_param`,
  `steady`, `persistent`, `keystorage`, `keydata`, `keyrefuge`, `vbmeta`,
  `vbmeta_samsung`, `bota`, `uh`, `uhcfg`, `sdb`, `sdc`, `sde` are never
  written. Note from `gta7litewifi` that Samsung's bootloader checks `up_param`
  signatures and refuses to boot if modified.

### Input, sensors and bus topology (stock)

Observed directly from `dumpsys input`, `dumpsys sensorservice` and
`/sys/class/input`, `/sys/bus/i2c/devices`, `/sys/bus/spi/devices`:

- **Touchscreen:** `sec_touchscreen` on `spi6.0` (`13900000.spi`).
- **S-Pen digitizer:** `sec_e-pen` (Wacom) on `i2c-8` at `0x56` (`11d40000.hsi2c`).
- **Buttons & switches:** `gpio_keys`, `hall` (cover), `wacom_hall` (S-Pen
  magnetic dock), `Exynos9610-Audio Headset Jack` (`sound/card0`).
- **Sensors:** TDK InvenSense `ICM42605M` (accelerometer + gyroscope) and
  Capella `VEML3328A` (ambient light / CCT).
- **PMIC & sub-PMIC buses:** `11a10000.speedy` (`i2c-12`: `0x00`, `0x01`,
  `0x02`) and `13840000.i2c` (`i2c-1`: `0x25`, `0x49`, `0x71`).

## Mainline kernel status (prior community work)

Upstream Linux has `exynos9610` `chipid` and `pinctrl` support merged; `clocks`
and SoC/board DTS series are still out of tree. An active community mainline
bring-up repository for this exact tablet
([`bmk-keyeast/pmos-gta4xlwifi`](https://github.com/bmk-keyeast/pmos-gta4xlwifi))
boots a modern mainline Linux kernel via
[`uniLoader`](https://github.com/ivoszbg/uniLoader) (packed into a Samsung
`boot.img` payload) to an on-screen debug shell (`simple-framebuffer`) with
working `clocks`, `pinctrl`, `syscon-reboot` and `ramoops`/`pmsg`.

Current mainline blockers tracked for this SoC/board (and the primary focus for
Phase M1 onward):

1. **USB gadget host enumeration:** `dwc3` and the USB PHY probe and register a
   UDC, but the host PC sees no device yet (active hypotheses: missing
   `TCXO_USB` reference clock bit 16 in PMU `0x704` and/or `SM5713` MUIC D+/D-
   routing).
2. **UFS storage:** no mainline Exynos 9610/9611 UFS probe yet.
3. **PMIC / charging (`SM5713`):** no mainline driver yet; unattended charging
   under mainline is unsafe until charger/fuel-gauge support exists.
4. **Display (native KMS), touchscreen, Wacom S-Pen, Wi-Fi, GPU (Panfrost
   Mali-G72) and audio:** pending USB + UFS bring-up.

<!-- SPDX-License-Identifier: MIT -->
# `gta4xlwifi` Hardware Discovery & Subsystem Map (`2026-12-23`)

Hardware facts collected from Stage 0 read-only adb captures on a retail
Samsung Galaxy Tab S6 Lite (2020 Wi-Fi, `SM-P610`, Android 13 `P610XXS7FYD1`,
stock kernel `4.14.113-27209537`) stored privately in
`~/android/reference/gta4xlwifi-stock/` (`[V]`), plus open-source mainline
bring-up references (`[I]`, to be verified on device once unlocked and rooted).

---

## 1. Platform & Boot Chain
- **SoC `[V]`:** Samsung Exynos 9611 (`ro.arch=exynos9610`,
  `ro.board.platform=universal9611`, 4x Cortex-A73 + 4x Cortex-A53, Mali-G72 MP3).
- **RAM `[V]`:** 4 GB (`MemTotal: 3797336 kB`).
- **Storage `[V]`:** 64 GB UFS across 5 LUNs (`sda`..`sde`). Single-slot
  non-A/B partition layout (`boot` = `sda12` 59 MiB, `recovery` = `sda13`
  67.8 MiB, `dtbo` = `sda10` 8 MiB, `super` = `sda25` 6.1 GiB, `userdata` =
  `sda32` 52.2 GiB).
- **Bootloader `[V]`:** Samsung S-BOOT `P610XXS7FYD1` (Bit 7), Download Mode
  (Heimdall/Odin), no fastboot. `sys.oem_unlock_allowed=1`.
- **Mainline chain-loading `[I]`:** `S-BOOT -> uniLoader -> mainline Linux
  Image + DTB` (proven to reach `simple-framebuffer` debug shell on `SM-P610`
  in `bmk-keyeast/pmos-gta4xlwifi`).

## 2. Display, Backlight & GPU
- **Panel `[V]`:** `1200x2000`, `240 dpi`, backlight exposed at
  `/sys/class/backlight/panel`, paired with the Himax `HX83102E` in-cell
  display/touch assembly (`dtbo` rev `05A`).
- **GPU `[I]`:** ARM Mali-G72 MP3 (Bifrost); target mainline driver is
  `panfrost` + Mesa once clocks, regulators and Mali opp tables are wired.

## 3. Input (Touchscreen, S-Pen & Keys)
- **Touchscreen `[V]`:** `sec_touchscreen` (`KEYBOARD | TOUCH | TOUCH_MT`) on
  `spi6.0` (`13900000.spi`) — **Himax `HX83102E`** (`himax_ts@0`,
  `compatible = "himax,hxcommon"`, firmware `tsp_himax/hx83102e_gta4xl.fw`,
  `spi-max-frequency = <0x6acfc0>`), verified from stock `dtbo` rev `05A`.
- **S-Pen digitizer `[V]`:** `sec_e-pen` (`KEYBOARD | TOUCH | SWITCH`) on
  `i2c-8` at `0x56` (`11d40000.hsi2c`) — **Wacom `W90xx`** (`wacom@56`,
  `compatible = "wacom,w90xx"`, `boot_addr = <0x09>`, `max_coords = <0x5820 0x34e0>`,
  `max_pressure = <0xfff>`, `max_x/y_tilt = <0x3f>`), paired with `wacom_hall`
  switch (`input10`).
- **Hardware keys & switches `[V]`:** `gpio_keys` (`input8`), `hall` cover
  sensor (`input9`), `Exynos9610-Audio Headset Jack` (`input7`).

## 4. Sensors
- **IMU `[V]`:** TDK InvenSense `ICM42605M` (accelerometer + gyroscope,
  6.25–200 Hz).
- **Ambient light `[V]`:** Capella `VEML3328A` (light + CCT, 5 Hz).
- **Grip / SAR sensors `[V]`:** `a96t3x6@20` (`a96t3x6` / `a96t3x6_wifi`) on
  `i2c-5` and `i2c-13` (`i2c-gpio`).
- **Voice DSP / SPI9 `[V]`:** `dbmd8_interface@0` (`dspg,dbmd8-spi`) on `spi9.0`.

## 5. I2C / HSI2C / SPEEDY Bus Inventory (`[V]` from `/sys/bus/i2c/devices` + stock `dtbo` rev `05A`)
| Bus | Controller | Addresses observed | Verified IC (`dtbo` rev `05A`) |
| --- | --- | --- | --- |
| `i2c-0` | `13830000.i2c` | `0x33` | `usbpd-5713@33` (`sm5713-usbpd,i2c`, USB-C PD controller) |
| `i2c-1` | `13840000.i2c` | `0x25`, `0x49`, `0x71` | `sm5713@49` (`siliconmitus,sm5713mfd`: MUIC `0x25`, charger `0x49`, fuel gauge `0x71`) |
| `i2c-3` | `13860000.i2c` | `0x56` | `s2mpb03@56` (`samsung,s2mpb03pmic`, sub-PMIC / camera PMIC) |
| `i2c-5` | `13880000.i2c` | `0x20` | `a96t3x6@20` (`a96t3x6`, grip/SAR sensor) |
| `i2c-6` | `13890000.i2c` | `0x1b` | `rt5665@1b` (`realtek,rt5665`, disabled on rev `05A` in favor of `cs47l15@0`) |
| `i2c-7` | `11d10000.hsi2c` | `0x4c` (`0x4d`) | `tas2562@4c` (`ti,tas2562`, dual stereo speaker amps: left `0x4c`, right `0x4d`) |
| `i2c-8` | `11d40000.hsi2c` | `0x09`, `0x56` | `wacom@56` (`wacom,w90xx` S-Pen EMR digitizer; `0x09` = bootloader) |
| `i2c-9` | `138a0000.hsi2c` | `0x2d` | `fimc-is-4ha@2D` (`samsung,exynos5-fimc-is-cis-4ha`, rear 8 MP camera) |
| `i2c-10` | `138b0000.hsi2c` | `0x2d` | `fimc-is-5e9@2d` (`samsung,exynos5-fimc-is-cis-5e9`, front 5 MP camera) |
| `i2c-11` | `13920000.hsi2c` | `0x0c`, `0x58` | `fimc-is-actuator@0C` (`dw9808` AF actuator) + `rear_eeprom@58` |
| `i2c-12` | `11a10000.speedy` | `0x00`, `0x01`, `0x02` | `s2mpu09mfd@00` (`samsung,s2mpu09mfd`, main PMIC over SPEEDY) |
| `i2c-13` | `i2c@20` | `0x20` | `a96t3x6@20` (`i2c-gpio` grip/SAR sensor) |

## 6. Audio, Connectivity, Storage & Power (`[V]` from stock `dtbo` rev `05A`)
- **Audio `[V]`:** Cirrus Logic **`CS47L15`** (`cs47l15@0`, `cirrus,cs47l15`
  over SPI, upstream `madera-spi` / `cs47l15`) + dual Texas Instruments
  **`TAS2562`** speaker amplifiers (`i2c-7@0x4c`/`0x4d`, upstream
  `sound/soc/codecs/tas2562.c`) + `samsung,abox` DSP.
- **Wi-Fi / Bluetooth / GNSS `[V]`:** Wi-Fi-only tablet (no cellular modem, no
  NFC, no fingerprint reader). Integrated Samsung S.LSI **`SCSC WLBT`**
  (`samsung,scsc_wifibt`) for Wi-Fi/BT and Broadcom `bcm4753` (`samsung,exynos54xx-bcm4753`)
  for GNSS.
- **MicroSD `[V]`:** `dwmmc2@13550000` (upstream `dw_mmc-exynos`).
- **Battery `[V]`:** Li-ion, `sm5713@49` (`siliconmitus,sm5713mfd`) +
  `usbpd-5713@33`. No mainline `SM5713` charger/PMIC driver yet — **do not
  leave charging unattended under mainline**.
- **USB `[I]`:** Exynos `dwc3` + USB PHY probe in community mainline builds,
  but host enumeration is currently blocked (suspected PMU `0x704` bit 16
  `TCXO_USB` and/or `SM5713` MUIC switching).

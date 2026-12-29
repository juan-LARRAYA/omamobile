<!-- SPDX-License-Identifier: MIT -->
# Omamobile — Samsung Galaxy Tab S6 Lite (2020 Wi-Fi, `gta4xlwifi`, `SM-P610`) Port Plan

- **Status (`2026-12-23`):** Stage 0 read-only stock facts captured on retail
  hardware (`P610XXS7FYD1`, locked bootloader, Knox `0x0`). Nothing written to
  the tablet yet. Details: [NOTES.md](NOTES.md) and
  [HARDWARE-DISCOVERY.md](HARDWARE-DISCOVERY.md).

---

## Single-Slot Safety Checklist (`CONTRIBUTING.md` §3.1)

`gta4xlwifi` is a single-slot (non-A/B) Samsung tablet with no fastboot; images
are flashed in Samsung Download Mode via Heimdall or Odin. Accordingly,
`device/gta4xlwifi/device.conf` stays on `BOOT_METHOD=ram-only`,
`BOOT_IMAGES=""` and `UFS_RW=""` so generic Omamobile tools refuse to touch the
device until a single-slot policy and storage guard path are agreed.

1. **Prerequisites before unlocking or flashing anything:**
   - Download and checksum-verify the exact stock Samsung firmware package
     matching the installed bootloader (`P610XXS7FYD1`, Bit 7) as the offline
     restore path.
   - Acknowledge that unlocking the bootloader wipes `userdata` and permanently
     trips Knox (`ro.boot.warranty_bit` `0` -> `1`).
   - Agree with the maintainer how the first backup is taken, before unlocking:
     a temporary recovery is itself a flash, and it needs this tablet's entry
     in `CONTRIBUTING.md` §3.1 first.
   - Then take a full read-only off-device backup of every partition except
     `userdata` and `super` (the raw LUNs `sdb`, `sdc` and `sde` included),
     checked against `sha256sum` taken on the tablet, into
     `~/android/reference/gta4xlwifi-nv-backup/` (never committed).
2. **Never-touch partitions:**
   - Never write `efs`, `sec_efs`, `cpefs`, `param`, `up_param` (signature-checked
     by S-BOOT), `steady`, `persistent`, `bota`, `uh`, `uhcfg`, `sdb`, `sdc`,
     `sde` or `vbmeta*` (except stock restore).
3. **Power/charging hazard under mainline:**
   - Until `SM5713` charger and fuel-gauge drivers are working on mainline,
     never leave the tablet charging unattended while running a mainline kernel.
4. **Button-by-button way back to stock Android (Download Mode):**
   1. Power the tablet completely off (or force restart by holding
      **Power + Volume Down** for ~10 s until the screen goes black).
   2. Hold **Volume Up + Volume Down** together and plug in the USB-C cable
      from the PC to enter Samsung **Download Mode**.
   3. Press **Volume Up** once at the warning screen to continue.
   4. Restore the verified stock `P610XXS7FYD1` firmware (`BL`, `AP`, `CSC`)
      using Odin or Heimdall.

---

## Bring-Up Milestones

| Stage | Goal | Exit criteria | Status |
| --- | --- | --- | --- |
| **M0** | Stage 0 stock capture, guarded descriptor, hardware map | `device.conf`, `NOTES.md`, `HARDWARE-DISCOVERY.md`, `PORT-PLAN.md`, `tools/pr-check` + `tests/boot-method` pass | **In progress** |
| **M0b** | Rooted / recovery capture (`live.dts`, `dmesg`, `/proc/iomem`, `/vendor/firmware` list) + full off-device NV backup | Complete hardware IC identification (panel, touch, Wi-Fi/BT, audio amps, SM5713, S2MPU09) and verified NV backup | Pending owner unlock |
| **M1** | **First light:** `S-BOOT -> uniLoader -> mainline Linux` + shared Omamobile initramfs | Framebuffer console (`simple-framebuffer`) + **USB gadget networking (`ssh root@172.16.42.1`)** working (unblocking `TCXO_USB` / `SM5713` MUIC) | Not started |
| **M2** | **Storage & rootfs:** Exynos 9610/9611 UFS driver + read-only storage guard | Arch Linux ARM + Omarchy boots from `userdata` (`sda32`, label `omamobile-root`) with all non-`userdata` UFS partitions `ro=1` | Not started |
| **M3** | **Usable tablet:** Touch (`spi6.0`), S-Pen Wacom (`i2c-8@0x56`), buttons (`gpio_keys`), GPU (`panfrost`), display KMS (`1200x2000`) | Hyprland + `omamobile-shell` interactive via touch and S-Pen | Not started |
| **M4** | **Daily basics:** Wi-Fi, Bluetooth, `SM5713` battery/charging, stereo speakers + 3.5 mm jack, `ICM42605M` / `VEML3328A` sensors, `s2idle` suspend, `omamobile-device-gta4xlwifi` package | `tools/phone-smoke` passes on real hardware | Not started |

---

## Reference sources

Check the licence of each file before taking code from one of these.

- Upstream Linux (`exynos9610` `chipid`, `pinctrl`)
- Samsung GPL kernel source for `SM-P610` (`4.14.113`)
- [`uniLoader`](https://github.com/ivoszbg/uniLoader) (Samsung `boot.img` chainloader)
- [`bmk-keyeast/pmos-gta4xlwifi`](https://github.com/bmk-keyeast/pmos-gta4xlwifi) (community mainline bring-up patches and findings for `SM-P610`)
- Omamobile single-slot Samsung references: `device/gta7litewifi/` and `device/r8q/`

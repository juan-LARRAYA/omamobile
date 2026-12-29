<!-- SPDX-License-Identifier: MIT -->
# Redmi Note 11 (spes) bring-up notes

Findings for the Redmi Note 11 port, newest first. It is a community port on one retail phone: global
model `2201117TL`, codename `spes`, SoC SM6225 (Snapdragon 680). It is the variant without NFC,
although its device tree asks for firmware from the `SPESN` folder. Every fact below was run or read
on that phone, and the date says when. Captures stay off the repository, and nothing here names the
phone: no serial, IMEI, MAC addresses or network names.

**This port does not follow the project's install path yet, and these notes say so plainly:**

- Omamobile runs from **slot A**, and no stock Android is left to boot. The project keeps stock on
  slot A and puts Omamobile on slot B (CONTRIBUTING.md §3.1). This phone has no §3.1 entry, and
  `tools/install-phone` has never run on it.
- Only `boot_a`, `vendor_boot_a`, `dtbo_a` and `userdata` were written for the port. `vbmeta_a`/`_b`
  and `vbmeta_system` are stock with flags = 3. Stock firmware partitions were rewritten once on
  2026-12-05 from Xiaomi's `V14.0.5.0.TGCMIXM` fastboot ROM to recover from a broken LUN 4 partition
  table, before the EFS backup was taken; `persist` and the EFS partitions (`modemst1`, `modemst2`,
  `fsg`, `fsc`) were not written (see 2026-12-05 below).
- The kernel is built from the [`sm6225-mainline` kernel tree](https://gitlab.postmarketos.org/sm6225-mainline/kernels/linux-v.7.2.1/-/tree/e127de2a6297931b1abce1fb5b13a415163c325e)
  (Linux `7.2.1-sm6225`, commit `e127de2a6297`), with the Qualcomm SM6225 board files of that tree.
  It is not `linux-omamobile`. An initramfs whose init chooser does a `pivot_root` into an Arch
  Linux ARM root on `userdata` (with Omarchy's and Omamobile's repositories) boots the session;
  `rmtfs`, `tqftpserv` and `qbootctl` run from that initramfs root in a chroot.
- There is no storage guard: the UFS partitions are not read-only from the first moment.

The upstream path is open work: a §3.1 entry, the board DTS and the panel driver in linux-omamobile,
a `device.conf`, and `omamobile-device-spes`.

## Hardware

- SoC: SM6225 (Snapdragon 680), four Cortex-A73 and four Cortex-A53. GPU Adreno 610.
- RAM: 4 GB. Linux sees 3570 MB; the rest is firmware carve-outs (modem, DSPs, Wi-Fi, video,
  TrustZone).
- Panel: 1080×2400 AMOLED at 90 Hz (`k7_38_0c_0a` on the bootloader's command line). Physical size
  67×149 mm.
- Touch: `fts_ts`. Wi-Fi: WCN3990 (`ath10k`). Speaker amplifier: AW87559.
- Partitions: A/B. Fastboot by buttons: from power-off, Volume down + Power.

## 2026-12-08: boot time and memory

- **`ssbd=force-on` on the command line:** without it, every syscall on the A73 cores made two SMC
  calls to the firmware for the speculative-store-bypass mitigation. With it, a `dd` benchmark ran
  78 times faster and `systemctl daemon-reload` went from 4.5 s to 0.6 s.
  `graphical.target` comes up 5.2 s into userspace, after 9.2 s of kernel: 14.4 s in all, down from
  18.5–21.9 s of userspace.
- **Memory in use** (MemTotal − MemAvailable), 19 minutes after boot with the session locked:
  1145 MB, down from 2423 MB.
  - Transparent huge pages set to `never`. glibc 2.43 asks for them on its arenas, so `madvise`
    still wasted 259 MB of zero pages.
  - A black 1080×2400 wallpaper. The 4267×2400 desktop wallpaper was loaded as four 40 MB GPU
    textures.
  - No resident Python helpers, and `uwsm-app` without its daemon.
  - Qt Quick without depth and stencil buffers, with the basic render loop (the basic render loop
    was later removed after it segfaulted in Qt Quick window teardown).
  - Qt Quick's texture atlas at 1024×1024 (`QSG_ATLAS_WIDTH`/`QSG_ATLAS_HEIGHT`). By default it
    is the power of two above the screen, 2048×4096: one 40 MB GPU buffer per window with images.
  - The portals started only on demand. The shell (Qt's gtk3 platform theme) and squeekboard
    (`GTK_USE_PORTAL=1`) were starting them at login.

  The biggest remaining parts are about 320 MB of GPU buffers (mostly the shell's full-screen
  layer surfaces) and the shell's QML and JS heap: about 140 MB for its core, plus 53 MB for the
  app drawer and 26 MB for the home screen, which stay loaded so that they open without dropped
  frames.

## 2026-12-07: phone, audio, clock, charger boot

- **Mobile data:** LTE works on SIM 1 through ModemManager, after `rmtfs`, `tqftpserv` and a UIM
  slot selection, at a cold boot too. SMS reach ModemManager.
- **Calls connect with no audio:** voice needs q6voice, which mainline doesn't have yet.
- **Speaker, microphone and earpiece work.** The speaker goes through the AW87559 amplifier and needs
  `aw87xxx_acf.bin` in `/lib/firmware`, plus an ALSA UCM profile for the SM6225 sound card with
  WCD9370, WSA8810 and the DMIC (Speaker, Mic, Headset, Headphones). The earpiece uses the
  AW87559's receiver profile, a device tree change. Headphones are untested.
- **Clock:** the PMIC RTC can't be written, and `rtc-pm8xxx` is a module, so the clock fell back to
  1970 at every boot. TLS then failed. A saved offset is now added to the RTC's reading when `rtc0`
  appears, and saved again after each NTP sync.
- **Charger boot:** when the phone powers on with the charger plugged in, the bootloader adds
  `androidboot.mode=charger` to the command line, and the touch driver doesn't register. A unit
  reboots once in that case, with a guard based on the RTC against a loop. This was tested with a
  faked command line only.
- **Watchdog:** `qcom_wdt` accepts at most about 32 s. `RebootWatchdogSec=30s` lets a hung reboot
  finish in about 50 s.
- **Power off hangs** in `device_shutdown()`. Without a console or pstore, it isn't known which
  driver blocks it.
- **Bluetooth audio works** (A2DP with AAC).

## 2026-12-06: suspend and power

- **Suspend:** s2idle enters and resumes by itself. The SoC never reaches a low-power state: the
  `vlow` and `vmin` counters in `/sys/kernel/debug/qcom_stats` stay at 0. Two causes are known:
  `clk_ignore_unused` and `pd_ignore_unused` are still on the command line, and the LPASS macro
  codecs (`a600000`, `a620000`, `a730000`) keep their clocks on.
- **Power** (unplugged, read from the battery's counters):
  - screen off, Wi-Fi only: 371 mW;
  - screen off, with LTE and Wi-Fi: 439 mW;
  - screen on at 40 % brightness: 971 mW, or 1094 mW with LTE.
- **Display through the msm DPU:** one DRM card, DSI-1 at 90 Hz. Before that, the port used
  simpledrm on the bootloader's framebuffer.
- **Touch to photon:** 33 ms median with a synthetic touch at 90 Hz (minimum 17.9 ms). The
  compositor's own floor is 29.5 ms.

## 2026-12-05: first boot of the Omarchy session

- **The bootloader always applies the stock `dtbo` overlay** (board-id 0x40022/0x20022), and aborts
  to fastboot within about 8 s when any of its 135 labels (`__fixups__`) is missing. It aborts with
  an empty `dtbo` or a custom one too. What boots:
  - a mainline DTB with board-id `0 0` and no `qcom,pmic-id`;
  - a sink node with one child and phandle per label, and its `/__symbols__` entries;
  - the stock `dtbo` with the root compatible set to `xiaomi,spes qcom,sm6225`. Without that
    compatible, the GPU fails with `Couldn't find UBWC config`.
- **`fastboot boot` doesn't work** on this bootloader, so images are tested on slot A.
  `vendor_boot` is 96 MB, so the initramfs has to stay small and leave the firmware out.
- **Display:** white screen with no picture. `dispcc-sm6375` uses `clk_rcg2_shared_ops`. With no
  driver holding the MDP clock, it parks `disp_cc_mdss_mdp_clk_src` on TCXO (19.2 MHz), and the MDP
  underruns on INTF1 for good; `clk_summary` still reports the cached 300 MHz. The fix: `clocks`
  and `power-domains` on the `simple-framebuffer` node, so the clock stays at 300 MHz.
- **Slot retries:** if nothing marks the boot successful, every boot uses up one retry, and slot A
  ends up `unbootable`. On this test phone, `qbootctl -m` runs at every boot to keep slot A from
  exhausting its retries. Because Qualcomm A/B phones store slot flags in GPT attributes, `qbootctl -m`
  rewrites LUN 4's partition table at every boot — the same table that `qbootctl -s` broke below. That
  automatic write is **outside the project's rules and is not an install path**:
  [CONTRIBUTING.md](../../CONTRIBUTING.md) §3.1 allows marking a Qualcomm A/B slot only as a narrow,
  per-device named exception, run by hand once per install of slot B's boot image and never from a
  service or at boot. A future slot-B install would mark the slot by hand under a §3.1 entry instead.
- **Never `qbootctl -s` on this phone (and the 2026-12-05 ROM recovery):** switching to slot B from
  Linux broke the partition table of LUN 4 (`boot`, `vendor_boot`, `abl`, `dtbo` and `vbmeta` of both
  slots). The bootloader then fell to fastboot with any image. Recovery ran manual `fastboot flash`
  commands with images from Xiaomi's stock `spes_global_images_V14.0.5.0.TGCMIXM` fastboot ROM (not
  `flash_all.sh`): `fastboot flash partition:4 gpt_both4.bin` and `fastboot set_active a` repaired
  LUN 4's GPT. Along the way, stock V14.0.5 firmware partitions were written to both slots (`abl_a/b`,
  `xbl_a/b`, `xbl_config_a/b`, `tz_a/b`, `hyp_a/b`, `rpm_a/b`, `devcfg_a/b`, `keymaster_a/b`,
  `qupfw_a/b`, `uefisecapp_a/b`, `imagefv_a/b`, `featenabler_a/b`, `dsp_a/b`, `bluetooth_a/b`,
  `modem_a/b`) plus `storsec`, `metadata`, `rescue`, `cust`, `logfs` and `multiimgoem_a/b`; `super`
  and `userdata` were left untouched. Neither `persist` nor the modem EFS partitions (`modemst1`,
  `modemst2`, `fsg`, `fsc`) were written (Xiaomi's own `flash_all.sh` and
  `flash_all_except_data_storage.sh` also comment out `persist` and never write `modemst*`, `fsg` or
  `fsc`). This recovery took place **before** the read-only backup of `modemst1`, `modemst2`, `fsg`
  and `fsc` later that same day (checksum-verified against the partitions, before `rmtfs` and the
  modem were first started); `persist` was not part of that backup.
- **Baseline input, USB and battery:** on first boot, the `fts_ts` touchscreen, power and volume keys,
  USB networking and SSH (`172.16.42.1`), and the battery fuel gauge all worked.
- **GPU:** Adreno 610 renders with freedreno. Arch's `mesa` 26.3.1 and `vulkan-freedreno` are needed
  for now: Omamobile's `mesa` package doesn't build freedreno yet
  ([#1140](https://github.com/omamobile/omamobile/pull/1140) proposes adding it).
- **Wi-Fi and DSPs:** the modem, ADSP and CDSP stay offline until the SPESN firmware is in place and
  `rmtfs` (read-only EFS) and `tqftpserv` run. Then `wlan0` (`ath10k`) and `rmnet` come up. The
  modem's EFS partitions were backed up first, with checksums checked against the partitions.
- **On-screen keyboard:** simpledrm reported 285×635 mm, so squeekboard was drawn too small and had
  to be scaled by hand.

<!-- SPDX-License-Identifier: MIT -->
# Pixel 8 Pro (husky) bring-up notes

Findings for the Pixel 8 Pro port, newest first. husky shares the zuma SoC (Tensor G3) with the Pixel 8 (shiba) and 8a (akita, [issue #1](https://github.com/omamobile/omamobile/issues/1)), so the SoC work is shared with those ports. Facts are marked [V] (checked, with the source) or [I] (an inference to check on a phone). Stage 0 flashed and booted nothing of ours: its only write was a Magisk-patched stock `init_boot_b` for the root capture (part 4), since rolled back. Our own builds run on slot B from M1 on ([BRINGUP-M1.md](BRINGUP-M1.md)).

Sources:

- `R/`: read-only queries of a retail Pixel 8 Pro (`bin/omamobile capture`, no root): facts only, no serials, IMEI or MACs.
- `U/`: upstream Linux (torvalds/linux master, 2026-10-21).
- `P/`: postmarketOS pmaports `device/testing` (2026-10-21).
- `G/`: Google's GPL kernel for this phone, `android-gs-shusky-6.1-android16` ([source.android.com: Build Pixel kernels](https://source.android.com/docs/setup/build/building-pixel-kernels)).

## 2026-12-25: USB replugs with main's rescue

Lef's phone (the Kioxia unit), slot B, on a desktop through a USB 2.0 hub, with SSH over Wi-Fi as the second link. The kernel was a local test build, not a published one: release `7.3.0-rc6-omamobile-push1-huskyall4-g54943f75538a`. The device package was a local build too (0.1.32 with open PRs on top), but its `omamobile-usb-rescue`, the service and the network file are the same as main's (sha256 compared).

- **Four replugs, four came back** [V]: the cable was pulled at the phone and stayed out for 12, 9, 9 and 62 s; the second time it went back in turned over. The desktop enumerated the phone each time, and SSH to `172.16.42.1` answered 1.2 to 1.4 s after that. The desktop logged one enumeration per plug and no USB error, the phone's kernel logged no USB error, and the phone wasn't restarted.
- **What the rescue logged** [V]: `usbsw=0x09` throughout, so the data switch never had to be closed. The UDC read `configured` through the three short pulls, also with the cable out; after the 62 s one it read `default` and then `configured` two seconds later.
- **Not tested**: a stuck plug like the one on [2026-11-26](#2026-11-25-and-2026-11-26-the-storage-guard-and-usb-on-lefs-phone), which is what the reconnect from [#1107](https://github.com/omamobile/omamobile/pull/1107) and [#1313](https://github.com/omamobile/omamobile/pull/1313) is for; the ACM port after a replug; and another kind of host, or a port without the hub.
- **Copies from the phone can stall** [V]: found later the same day, on the same kernel, cable and hub, but with a newer device package. That one was a local 0.1.43 build: main as of 2026-12-24 with [#1486](https://github.com/omamobile/omamobile/pull/1486), [#1552](https://github.com/omamobile/omamobile/pull/1552), [#1574](https://github.com/omamobile/omamobile/pull/1574) and two local changes on top, so its rescue was #1574's, not main's. The four replugs above ran before it was installed. A 3 MB copy from the phone over USB takes about 0.3 s when it works. Many stood still for seconds, and 9 of 24 hadn't finished when my 40 s limit stopped them. It was the same with the rescue service stopped. From the desktop to the phone over USB, and from the phone over Wi-Fi, none of 5 copies each stalled. During a stall nothing leaves `usb0`, new SSH connections over USB time out and pings wait, then everything goes out at once. The USB controller's queue is empty meanwhile. That fits `f_ncm`'s stranded tail: its timer finds every USB request in use and isn't started again. [Kernel #225](https://github.com/omamobile/linux-omamobile/pull/225) is the open fix here, and upstream has its own (`78585f90feb3`, in 7.3.7). Neither has run on this phone. Until then, copy from the phone over Wi-Fi.
- **What the matrix takes from this**: #1107 is merged and replugs have run on main's rescue, which is what the row was waiting for. USB net moves from testing to partial and not to works, because copies from the phone can stall for seconds or longer ([kernel #225](https://github.com/omamobile/linux-omamobile/pull/225)).

## 2026-12-19 and 2026-12-20: calls, texts and data on the modem

Lef's phone (the Kioxia unit), slot B, with a physical SIM. Every call and text was between my own two lines. The kernel was a local test build, not a published one: release `7.3.0-rc6-omamobile-push1-huskyall4-g54943f75538a`, on upstream as of 2026-12-06 (0a57931eb8), with my open and local work on top: the zuma AoC series ([#313](https://github.com/omamobile/linux-omamobile/pull/313)) and its sound card, the fingerprint node ([#314](https://github.com/omamobile/linux-omamobile/pull/314)), the panel's local high brightness mode ([#352](https://github.com/omamobile/linux-omamobile/pull/352)), the gauge model ([#301](https://github.com/omamobile/linux-omamobile/pull/301), since merged), charger, gauge and USB-C host changes, NFC and Wi-Fi (P2P, firmware reset) fixes, and an SPI patch that polls the RX FIFO when the interrupt is late (32941004b2a2, not in a PR). Test overlays on top: NFC, MFC, MIF devfreq, the ATL gauge model, thermal trips, the AoC sound card, the fingerprint sensor and the GNSS nodes.

For the modem there was more on top, none of it in a PR: `pcie_0`, its PHY, the modem and the CPIF nodes in the device tree, the shared memory mapped uncached (what the CP needed to boot, as on the 9a), larger ramoops records, and a `cpif.ko` with extra logging and a `pin_link` switch that keeps the PCIe link powered. `pin_link` was on for these runs: the one run with a SIM and without it ended in a SoC reset 31 s after the RIL started, cause unknown. Userspace was test scripts first, then local builds of `omamobile-modem-sit` (0.3.57.s44husky1219, then 0.3.59.husky1220all-1 to all-12) and `mmd` (0.1.5.husky1219). Google's `cbd` and `rfsd` start the modem from the vendor chroot; no Android `rild`. All of it was started by hand. The modem's NV partitions matched the backup at every check I logged. The hold in [MODEM-PLAN](MODEM-PLAN.md) is over for this phone.

- **LTE and data** [V] (2026-12-19 and 20): registered 2 s after radio on in one run. Ping about 28 ms, a download at about 125 Mbit/s, and Chromium with Wi-Fi off (fast.com about 190 Mbit/s). IPv4 only: IPv6 had no default route.
- **Texts** [V] (2026-12-20): in and out. Over IMS an outgoing text was refused (RP cause 98); sent with the older non-IMS request (CS domain) it arrived in 3.6 s.
- **Outgoing calls** [V] (2026-12-19 and 20, VoLTE): 17 dials the modem accepted, on builds and settings that changed between runs, so this isn't a success rate for one build. 5 ended before ringing (cause 128 in the 4 where it was logged). The other 12 rang: 3 ended right as they were answered (two with SIP 408), 2 were released after about 20 s and 2 after about 34 to 36 s, 2 never showed as active on the 8 Pro and were hung up from its side, and 3 ended because I or the script hung up, after about 12, 16 and 120 s, so only one got past the point where the others dropped. I don't know the cause of the early ends or the drops. IMS doesn't register on every start.
- **The 8 Pro's microphone** [V]: heard on the other phone, through the AoC's voice path.
- **Incoming calls** [V] (2026-12-20): unreliable, 7 tries. Three got "not available" and never reached the phone (one more boot saw no ring, but I don't know if a call was made). Four rang on it: one answer was refused by the modem, two were answered (17:39 and 17:58), and at 21:03 it rang while the caller heard busy, and the call screen stayed up. The two answered ones and the busy one had the RIL poke the link once a second and send the screen-on message; the refused one had neither, so whether they help isn't settled. The other phone heard me on the first of them only.
- **The other side was never heard on the 8 Pro** [V]: the output was off on the first answered call, and on the second the heat guard refused the speaker (63 °C, the limit is 60 °C), which also dropped the microphone. The Mute and Speaker buttons did nothing; a later build has a fix for both, but no answered call has tested it.
- **Heat** [V]: up to 63 °C with the modem up, with peaks of 66 °C during a dial and 69 °C some minutes after one.
- **Not tested**: emergency calls, an eSIM, 2G calls, sleep with the modem up, a start at boot, and any of this on a published kernel.
- **What the matrix takes from this**: calls, texts and data work by hand on a local stack, with the gaps above, so Modem moves from no to testing.

## 2026-12-13 and 2026-12-20: the first GNSS fixes

Lef's phone (the Kioxia unit), slot B. Started by hand each time, on local test kernels with the bus and receiver nodes switched on by the overlays from [#1111](https://github.com/omamobile/omamobile/pull/1111) (`gnss-bus-test`, `gnss-test`; `pmic-2` was already on through the sensor rails of [kernel #313](https://github.com/omamobile/linux-omamobile/pull/313)). The driver is the tree's `bcm4775x-gnss`, blacklisted and loaded with `modprobe`. `lhd`, `gpsd` and the chip's patch come from the owner's factory image, through `omamobile-gnss`'s vendor chroot. Positions are not recorded here or in any log I share.

- **The driver and the chip** [V] (2026-12-13): the bus came up as `spi1` (Google's `spi_21`), the driver bound with the rails off, and opening `/dev/ttyBCM` powered the chip. SPI frames went both ways, the patch loaded, and the chip answered its version request and reported `ESW:READY`.
- **First fix** [V] (2026-12-13 13:34, outdoors, a hand run of the vendor stack without the package's service): about 3.5 min after the start of the watch, 6 satellites at the fix. It held until I stopped it at 13:42, 445 reports, with 15 satellites at the end. SoC 45 to 47 °C. The kernel was that day's local `...huskyall2-g22c90e907b8b`, from my boot log of that day; it doesn't have the SPI patch named below.
- **A fix through the package** [V] (2026-12-20 15:15, at the window, Wi-Fi on, screen off): `omamobile-gnss` 0.2.16-1, a local build with husky's receiver added. Cold start with the time and the orbit download (LTO) given: first fix in 23.8 s, 14 satellites used, SoC at most 54 °C. One run. The kernel was a local test build, not a published one: release `7.3.0-rc6-omamobile-push1-huskyall4-g54943f75538a`, on upstream as of 2026-12-06 (0a57931eb8), with my open and local work on top: the zuma AoC series ([#313](https://github.com/omamobile/linux-omamobile/pull/313)) and its sound card, the fingerprint node ([#314](https://github.com/omamobile/linux-omamobile/pull/314)), the panel's local high brightness mode ([#352](https://github.com/omamobile/linux-omamobile/pull/352)), the gauge model ([#301](https://github.com/omamobile/linux-omamobile/pull/301), since merged), charger, gauge and USB-C host changes, NFC and Wi-Fi (P2P, firmware reset) fixes, and an SPI patch that polls the RX FIFO when the interrupt is late (32941004b2a2, not in a PR). Test overlays on top: NFC, MFC, MIF devfreq, the ATL gauge model, thermal trips, the AoC sound card, the fingerprint sensor and the GNSS nodes. That boot also had the modem test device tree and `cpif.ko`; the modem had been stopped a few minutes before.
- **It doesn't start offline** [V] (2026-12-20 14:43): with no internet the start waited on a DNS lookup for the orbit server for over 70 s, until I stopped it, and `lhd` and `gpsd` never ran. The lookup has no time limit in main's package either. A 3 s limit is built, not run on the phone.
- **What main lacks**: the nodes are disabled in `zuma-husky.dts`, and main's `omamobile-gnss-start` looks only for the Pixel 7 Pro's SPI5, so on husky it stops with nothing to do.
- **Not tested**: a start at boot, a fix without assistance through the package, SUPL, how accurate the position is, and GNSS across a sleep.
- **What the matrix takes from this**: it works by hand and isn't on by default, so GNSS moves from no to testing.

## 2026-12-16: the gauge model is merged, and what the gauge reads on Lef's phone

[Kernel #301](https://github.com/omamobile/linux-omamobile/pull/301), Google's ATL battery model in `zuma-husky.dts`, merged on 2026-12-16 (59e340b4909b). It is not in a release kernel yet: the newest tag is `kernel-2026.11.24`, and the merge is after it.

- **The model loading from the board file** [V] (2026-11-27, @gitColinX's 8 Pro, [his boot](https://github.com/omamobile/omamobile/issues/761#issuecomment-7224556155)): his kernel with only the DTB of #301's commit at the time (`bff88678d742`) added, no overlays. The gauge's Status read 0002 before and 0000 after. The log has `battery model loaded (DesignCap 0x9cf, TaskPeriod 0x2d00)`, `charge_full_design` reads 5022000, and the temperature reading went from 22 °C to 32 °C. The percentage went from 99 % the night before to 90 %. He then logged [a charge from 10 %](https://github.com/omamobile/omamobile/issues/761#issuecomment-7252820056): it stopped at about 80 % and stayed there for about 12 hours, which he can't explain, and after a replug and a second top-up it reached 90 % at 4.327 V.
- **Lef's phone** [V] (the Kioxia unit, slot B). The kernel was a local test build, not a published one: release `7.3.0-rc6-omamobile-push1-huskyall4-g54943f75538a`, on upstream as of 2026-12-06 (0a57931eb8), with my open and local work on top: the zuma AoC series ([#313](https://github.com/omamobile/linux-omamobile/pull/313)) and its sound card, the fingerprint node ([#314](https://github.com/omamobile/linux-omamobile/pull/314)), the panel's local high brightness mode ([#352](https://github.com/omamobile/linux-omamobile/pull/352)), the gauge model ([#301](https://github.com/omamobile/linux-omamobile/pull/301), since merged), charger, gauge and USB-C host changes, NFC and Wi-Fi (P2P, firmware reset) fixes, and an SPI patch that polls the RX FIFO when the interrupt is late (32941004b2a2, not in a PR). Test overlays on top: NFC, MFC, MIF devfreq, the ATL gauge model, thermal trips, the AoC sound card, the fingerprint sensor and the GNSS nodes. So the model is in that device tree twice, from #301 and from the overlay, with the same data. On 2026-12-14: 61 %, 3.997 V, 34.0 °C, `charge_full_design` 5022 mAh, `charge_full` 5016 mAh. On 2026-12-16: 85 %, 4.293 V, 29.8 °C, `charge_full` 4980 mAh, `cycle_count` 3. The gauge driver and its bus come up on their own.
- **What Lef's phone doesn't show**: the load itself from #301. On 2026-11-26 a DTB with #301 booted here, but the gauge had had no power-on reset, so nothing loaded. The model has been in the gauge since the overlay loaded it in November, or was loaded again since; which one wasn't checked.
- **How right the percentage is** isn't known. 4.316 V read 92 % on 2026-11-14 and 4.293 V read 85 % on 2026-12-16, on the same phone, and no charge has been measured against it. A logged discharge would settle it.
- **What the matrix takes from this**: the model is no longer missing from the tree, so the cell says what is still open, a release kernel with #301 in it and a check of the percentage. Battery stays partial.

## 2026-11-27 and 2026-12-05: GPU DVFS and the session on Lef's phone

Lef's phone (the Kioxia unit), slot B. The kernel was a local test build, not the published `omamobile`: release `7.3.0-rc6-omamobile-push1-g12ca2feedf92` (the GPU parts are the merged [kernel #157](https://github.com/omamobile/linux-omamobile/pull/157) and [#158](https://github.com/omamobile/linux-omamobile/pull/158)), `mesa 1:26.2.4-1.4`, `hyprland 0.57.0-3.3`.

- **DVFS** [V] (2026-11-27, 07:5x, on the cable, screen off, 53 °C at the start): `1f000000.gpu` runs `simple_ondemand` over 13 OPPs, 150 to 890 MHz. Under `glmark2-es2-drm --off-screen` (texture, phong, terrain, 8 s each) it went from 150 to 467/521 MHz within 2 s, then stepped down to 302 MHz as big-thermal reached 58 °C, and was back at 150 MHz after. The step-down is `omamobile-husky-thermal` ([#946](https://github.com/omamobile/omamobile/pull/946)) writing devfreq `max_freq`; the thermal framework's GPU cooling device stayed at 0. glmark2 scored 436 (terrain under that cap). On 2026-12-05 `trans_stat` showed transitions from 150 MHz to 302, 419, 467 and 890 MHz since the boot.
- **The session** [V] (2026-12-05): panthor is bound to `1f000000.gpu` and owns `renderD128`; Hyprland's log reads `Creating CDRMRenderer on gpu /dev/dri/renderD128` and `Renderer: Mali-G715 MC7 (Panfrost)`, and Hyprland, Xwayland and the portal hold the render node.
- **GPU use with the screen on** [V] (2026-11-27 23:3x): over 60 s, starting with the screen on and ending with it off, the GPU was active 392 ms; the largest DRM client had about 400 MB resident. Runtime suspend wasn't read.
- **Not checked here**: GLES 3.2 contexts (Hyprland's first `eglCreateContext` with 3.2 fails with `EGL_BAD_MATCH` and it falls back to 3.0).

## 2026-11-25 and 2026-11-26: the storage guard and USB on Lef's phone

Lef's phone (the Kioxia unit), slot B. The kernel was a local test build, not the published `omamobile`: release `7.3.0-rc6-mct1121-omamobile-push1-g1a128f5f61d8`, with test overlays (NFC, MFC, MIF devfreq, the ATL gauge model and a 4.45 V float; on 11-26 also thermal trips and the AoC's sensor rails) and test builds of the charger and gauge modules. Its initramfs is the shared `initramfs/init`, packed by `bin/omamobile` from a local checkout whose commit wasn't recorded. `omamobile-device-husky` was 0.1.23.hz1-1, a local build of a branch with the 60 Hz default, installed with `pacman -U`, not from a channel. The copy of that package file kept on the desktop (its sha256 matches the install record) has main's storage rule and `20-usb-gadget.network` apart from the project's old name in a comment, and its `omamobile-usb-rescue` matches the one at [#1107](https://github.com/omamobile/omamobile/pull/1107)'s second commit (52936b704b): it wakes on udev events, plus a look every 30 s, instead of every 2 s, and when it wakes it does what main's does (VBUS valid and USBSW_CTRL not 0x09: write 0x09).

- **Storage guard** [V] (2026-11-25, between 20:20 and 20:30): only `boot_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`, `dtbo_b` and `userdata` writable, the other 56 partitions read-only, and `/dev/sda` absent. Only that summary was kept, not the partition listing itself. 6 and 56 make 62, the count in Lef's `tools/phone-smoke` report of 2026-11-23 on the same kernel release and package (an earlier overlay set; the report is kept locally, not in this repository): "62 partitions; only userdata and slot b's boot images writable", root "ext4 on userdata". It is also the 62 the U2 probe found on this unit ([2026-10-31](#2026-10-31-a-second-phone-kioxia-256-gb-ufs-40)). No write was tried on a read-only partition; like the Pixel 7 Pro's record ([cheetah NOTES, 2026-10-19](../cheetah/NOTES.md#2026-10-19-the-guards-allowlist-from-the-descriptor-the-temperature-guard-on-the-phone)), this rests on the read-only flags and the missing whole-disk node.
- **ACM** [V] (2026-11-25): both ways over the gadget's ACM function, phone `ttyGS0` to desktop `ttyACM0` and desktop to phone; 14 of 14 bytes recorded. That is the serial port; a login on it after the handover to Arch was not tried.
- **A replug** [V] (2026-11-25): the cable was out from 20:25 (a screen-on test on battery) to 20:49:59. The rescue logged `usbsw=0x09 vbus=1 udc=default`, and SSH to `172.16.42.1` over USB was back within about 5 s; the SSH is what shows the link came back, not the logged UDC state (the stuck plug below logged the same line). The 11-23 smoke report had the gadget bound to `11210000.usb`.
- **A replug with the switch open** [V] (2026-11-26 10:37, the phone's journal of that boot, saved after the restart below; same release): when VBUS came back the rescue read USBSW_CTRL 0x00, logged `VBUS valid, USBSW_CTRL 0x00: closing the data switch`, and the switch read 0x09 after. The UDC state read `configured` the whole time, even with the cable out, so it says nothing about the link here, and whether SSH came back over USB was not recorded.
- **A replug the rescue can't get out of** [V] (2026-11-26, the same saved journal): after an unplug at 20:44:58, VBUS came back at 20:45:09 with the switch closed (0x09) and the UDC in `default`. The desktop logged "unable to enumerate USB device" on each try (that host log wasn't saved). Two more replugs (20:48, 20:59) left it in `default` (the last read was at 20:59:29), until the phone was restarted at 21:12. The rescue on main only looks at the switch and VBUS, so nothing on main handles this. #1107's third commit reconnects the gadget through the UDC's `soft_connect`. That write was tried by hand once, at 21:14, after the restart and on a working link: the UDC went to `not attached` and back to `configured`, and the desktop enumerated the phone again. It has never run on a gadget stuck in `default`, and #1107's reconnect hasn't met a real stuck plug yet.
- **What the matrix takes from this**: Storage is on by default (the guard in the initramfs, the udev rule in the device package; CONTRIBUTING §3.2). On this phone the guard held in the U2 probe (only the six allowlisted partitions writable, `/dev/sda` removed) and the guard row of `tools/phone-smoke` passed on a signed development-channel install made with `tools/install-phone` (U4), both on [2026-10-31](#2026-10-31-a-second-phone-kioxia-256-gb-ufs-40); on the published kernel the same row passed on Brett's phone ([2026-11-13](#2026-11-13-display-gpu-and-cpu-dvfs-on-merged-omamobile)); and the partition-by-partition check above ran on a local test kernel. So Storage moves to works. USB net stays testing: the replugs above ran the udev-event rescue, not main's, and the stuck plug is what #1107 is for. It moves once #1107 is merged and a replug has run on main's package.

## 2026-11-21: power off with the RTC fix, and upower at a critical battery

Colin's phone, `omamobile` at `d832a9890f63` (`7.3.0-rc6-omamobile-push1-gd832a9890f63`), the
last commit of [linux-omamobile#262](https://github.com/omamobile/linux-omamobile/pull/262)
and nothing after it: built in WSL, written to slot B with `bin/omamobile flash`, modules
from `bin/omamobile modules-push`. The device tree, `dtbo`, `init_boot` and `vendor_boot`
images are byte for byte the ones of `82f31d3a7`, which the phone ran before. Slot B read 2
tries before each run and was never marked successful; every start from off spent one.

- **The precondition** [V]: the RTC regmap (`firmware:power-management:pmic-1-rtc`) reads
  `0x02` `0e` and `0x03` `0f` on `82f31d3a7` (2026-11-20) and again on this kernel after every
  start. The bootloader arms WTSR at every start and the kernel clears it only at power off,
  so these bytes do not show the fix.
- **Power off by hand, cable out** [V]: `systemctl poweroff` over Wi-Fi at 14:59:50 (MST).
  The journal ends at 14:59:56 and `journalctl --list-boots` has no boot until Power was held
  at 16:04:20, 1 h 4 min later.
- **Power off by upower, cable out** [V]: a runtime-only upower config in `/run`: the drop-in's
  two settings, then a later file with `PercentageLow=99`, `PercentageCritical=98` and
  `PercentageAction=97`, so only `CriticalPowerAction=PowerOff` is the drop-in's and its `3`
  did not act (`/etc` untouched). The phone was at 100 % and the cable was pulled. The last
  read before was 98 % at 17:25:14 and the first after the restart was 97 %; at 17:25:41
  logind logged `poweroff requested from client PID … ('upowerd')`, then "The system will
  power off now!", and the journal stopped at 17:25:43. The phone was dark and did not answer;
  the next boot is at 17:46:38, when Power was held (21 min). `GetCriticalAction` read
  `PowerOff` while the config was armed and `Sleep` again after that start.
- **upower reads percentages as whole numbers** [V, source and this unit]: upower 1.91.5's
  `up_config_get_double()` (`src/up-config.c`) keeps the value in an `int`. A first run with
  99.8, 99.5 and 99.0 read as 99, 99 and 99, which are not descending, so upower reset all
  three to 20, 5 and 2 and the warning level stayed `none` at 99 %. With 99, 98 and 97 it read
  `low` at 99 %, `critical` at 98 % and acted at 97 %. The drop-in's 3 is a whole number.
- **The package on the phone** [V]: built on the phone from this change with
  `tools/phone-install-package` and installed with `pacman -U` (0.1.16 to 0.1.22; the only
  other change in that range that installs files is the `omarchy-trace` Plymouth theme, #945
  for #266, installed but not the active theme). The drop-in is the committed file byte for
  byte, `pacman -Qkk` reports 0 altered files, and `GetCriticalAction` read `Sleep` before and
  `PowerOff` after `systemctl restart upower`. The phone was not restarted.
- **The kernel check** [V for the read, 2026-11-24; the unit not run on the phone]: Derek
  asked on #997 for the package to check the running kernel, since 8 Pro owners flash their
  own. linux-omamobile#262 adds no log line, sysfs file or module parameter, and its files are
  built in. Its first commit widens the RTC regmap's write table from `CTRL..UPDATE` to
  `CTRL..WTSR`, and `regmap_access_show()` prints that from the driver's tables, reading no
  PMIC register. On this kernel, `head -8` of
  `/sys/kernel/debug/regmap/firmware:power-management:pmic-1-rtc/access` read `y y y n` for
  00 to 03, `y n y n` for 04 and 05, `y y y n` for 06 and 07 (28 lines). Without the commit 02
  and 03 read `y n y n` (from the source, not seen on a phone). 0.1.39's
  `omamobile-upower-critical` places the drop-in only when 02 and 03 are writable, and
  removes it on any other answer.
- **upower acts on the battery's own reading** [V for the reading, not tested at 3 %]: the
  charger driver is blacklisted, so upower sees only the battery. With the cable in at full
  charge the battery read `Discharging` at times, with the current within 7 mA of zero (the
  watcher log, 17:04 to 17:09). So on a weak port at 3 % this file could power the phone off
  while it is plugged in, as the 7 Pro's would (device/cheetah/SUSPEND-PLAN.md 6.6).
- **A real 3 %** [V, the phone's journal; added 2026-12-04]: with this kernel and 0.1.22's
  drop-in, upower powered the phone off at 3 % three times: 2026-11-26 09:14, before the
  battery model (it stayed off until it was plugged in, 2 h 29 min later), and 2026-11-27
  23:15 and 2026-11-29 20:50, with the ATL model from
  [linux-omamobile#301](https://github.com/omamobile/linux-omamobile/pull/301). Each time
  logind logged `poweroff requested from client … ('upowerd')` and systemd powered off
  cleanly.
- **An upgrade to a version without the gate** [V, the phone; added 2026-12-21]: this phone
  had 0.1.25 of this change from `tools/phone-install-package` (2026-12-05), then
  `omarchy update` on 2026-12-18 installed the repository's 0.1.32, which has no gate. pacman
  kept the `/etc` copy (no package owns it, and the hook ran only on Remove), and the gate,
  its unit and the hook were gone. upower powered the phone off at 3 % on 2026-12-19 05:47 and
  2026-12-20 11:12, which is right on this kernel, but on one without linux-omamobile#262 that
  copy is the restart loop the gate is for. So the hook runs on Upgrade too.
- **Not tested:** this file on a kernel without linux-omamobile#262 (the restart at 3 % is
  expected from #578, not run); power off with the cable in on this unit (Somnius ran it for
  linux-omamobile#262); what plugging in the off phone does (the 7 Pro starts a dark
  charging boot for that, `omamobile-charger.target`; husky has none); akita and tegu.

## 2026-11-18: screen look stopgap (#537)

After boot the 8 Pro's picture looks washed out: true black is fine (a full-screen 0,0,0 looked the same as the panel off, 4 rounds), but the mid-tones look flat. Hyprland's own transfer curve isn't it (`render:cm_sdr_eotf` default vs gamma22 looked the same in a blind A/B with an identical pair). A screen shader of `pow(rgb, g)` was judged by eye in blind rounds on Lef's phone on 2026-11-14 [V]: round 2 picked 1.5 and found no change washed out; round 3 picked 1.6, with 1.7 a bit dark, 1.35 a bit bright and added saturation the worst; round 4, on 1.55, picked gain 0.85 and 0.92 and found lower saturation worse. `omamobile-device-husky` ships `pow(rgb, 1.55)` then x0.88 as a stopgap, off by default and turned on by an owner marker (`~/.config/omamobile/screen-look-on`). With it on and the phone idle, the GPU stayed at 150 MHz, its lowest clock [V]. The cause is unknown [I]: stock's tables read later don't explain a curve like this ([#537 correction](https://github.com/omamobile/omamobile/issues/537#issuecomment-6876568016)), and one other owner's unit looked deeper for a while on 2026-11-15 with nothing changed in software, so panels or the panel's state after the bootloader may differ. The real fix belongs in the display path. See [#537](https://github.com/omamobile/omamobile/issues/537#issuecomment-6875041006).

## 2026-11-18: the torch tile and a held volume key, the third phone

Colin's phone, published `omamobile` at `82f31d3a7` (the kernel). The two packages
did not come from one update. omamobile-shell 0.2.108 (built 2026-11-09) came in the
root image built on 2026-11-09: `tools/build-rootfs` with the signed packages from
`tools/fetch-published --channel development`, an image that follows the stable
channel; it has not been updated since. omamobile-device-husky 0.1.16 was built on
the phone on 2026-11-18 from a checkout of `main` (17f9a3cd) with
`tools/phone-install-package` and installed with `pacman -U`, not from a channel
(development's own 0.1.16 was built on 2026-11-19, after this install; stable has
0.1.13).

The quick-settings torch tile turns the LED on and off, and holding Volume Up gives
no stutter (the ROADMAP's Buttons note is from Lef's phone). Checked by eye, nothing
logged. Hyprland on this phone reports `input:repeat_rate` 40 and
`input:repeat_delay` 250 (read 2026-11-20): Omarchy's defaults, from
`/usr/share/omarchy/default/hypr/input.lua` in `omarchy-settings` 4.0.6. The user's
`input.lua` has both lines commented out, and no package of ours sets either.

## 2026-11-19 to 2026-11-21: SoC temperatures and the thermal guard (`omamobile-husky-thermal`)

One Pixel 8 Pro, read over SSH (model read back as "Google Pixel 8 Pro" each time). Temperatures are the hottest of the four ACPM TMU zones (big/mid/little/gpu), whole degrees. These are the numbers the guard's 56/58/60 C defaults came from; they are one phone, so the defaults stay a guess until other owners add theirs.

- **Idle, screen off** [V] (`7.3.0-rc6-omamobile-push1-g0124dfcad569`, 2026-11-19/20): 53 to 57 C, the four zones within 1-2 C of each other. The published `zuma.dtsi` has no idle states, which is the likely reason the floor is this high [I].
- **On the charger, CPUs idle** [V] (same kernel, 2026-11-19): 61 to 62 C with load ~0.5. Lower clocks did not bring it down: the heat there is not from the CPUs.
- **Trips moved down** [V] (same kernel, 2026-11-19): passive trips rewritten to 58/60 C through sysfs, keeping the DT hysteresis (5 C on the first trip, 10 C on the second, which sysfs can't change). At 53-55 C idle the big and mid clusters stayed at their lowest level for 2+ minutes, since the 60 C trip only lets go below 50 C. Reverted. A trip of our own with 1-2 C hysteresis (a DT change) has not been tried.
- **Floor under load** [V] (same kernel, 2026-11-19, 8 busy loops, screen off, battery): an earlier build of the guard holding everything at the floor (324/402/500 MHz, GPU 150 MHz) kept 59-60 C for about 3 minutes, then 61 C.
- **Screen on, 120 Hz vs 60 Hz** [V] (2026-11-21, lock screen, 60 s each, two pairs): the display controller takes 121 IRQs/s at 120 Hz and 60 at 60 Hz with Hyprland near idle; the SoC rose 2 and 1 C at 120 Hz (56 to 58, 57 to 58) and 1 and 0 C at 60 Hz (56 to 57, 57 to 57). On the wall charger, with the earlier guard capping the clocks, about 3-4 minutes of an idle lock screen at 120 Hz reached 60 C (a separate run; that log is not in the repository). The A/B pairs have no charger state or `uname -r` logged.
- **CPU idle state C2** [V] (2026-11-21, idle-state test kernel `7.3.0-rc6-omamobile-push1-g913e5dfbe85c`, screen off, battery, 48 samples of 5 s each): -521 mA with C2 allowed against -550 mA with it off, SoC 52 C in both. That kernel is a test build, not the published one.
- **Stock** [V] (Google's `zuma-shusky-thermal.dtsi` and the FOPLP `zuma-b0-foplp.dts`): the CPU zones list a 75 C active trip and a 95 C passive (control_temp) trip, 100 C on LITTLE (we did not check the governor properties, so what each trip does is not verified), and the board's `quiet_therm` NTC has 56 C passive, 57 C and 59 C shutdown trips. The 37-55 C throttling is in the thermal HAL's `thermal_info_config_husky.json` on skin sensors built from those NTCs. We can't read any of them yet: the published tree has no S2MPG15 meter/ADC driver (our out-of-tree test drivers are not in it), and the gauge's own temperature reads 22.0 C until its model or thermistor setup is loaded.
- **Not measured**: what the phone is like to use at the floor (scrolling, a video, a call), and the guard's current head installed from the package after a reboot.

## 2026-11-15: Bluetooth, haptics, the torch and the gauge on merged `omamobile`, a third phone

Colin's phone, the third unit (Samsung 128 GB UFS 3.1, SKU G1MNW; [2026-11-08](#2026-11-08-a-third-phone-samsung-128-gb-ufs-31-still-locked)), unlocked since, with Google's CP3A.261005.005 on slot A and Omarchy on slot B. Kernel: `omamobile` at `82f31d3a7`, unchanged (`7.3.0-rc6-omamobile-push1-g82f31d3a7a35`, flashed with `bin/omamobile flash` on 2026-11-13). Firmware from the owner's own factory image with `tools/extract-vendor-firmware -d husky -s G1MNW` ([#722](https://github.com/omamobile/omamobile/pull/722)), installed under `/usr/lib/firmware/updates`. `omamobile-device-husky` 0.1.13 from [#752](https://github.com/omamobile/omamobile/pull/752) (0.1.12 plus the Bluetooth address step; merged 2026-11-15). Each item below was checked by a person at the phone.

- **Bluetooth** [V]: hci0 loads the patch (`BCM4398D0 G5SN_V17_HK3 REL BR:0169 FW:b8718197dc`), is powered at boot and takes the bootloader's address (#752). A pair of AirPods Pro paired from the Settings page, connected on PipeWire's `a2dp-sink` profile, and a quiet 440 Hz tone played through them was heard (2026-11-13). The same pairing and tone had also worked on 2026-11-12 on a test kernel with device-husky 0.1.10, before the address step. Calls over the Handsfree profile were not tried.
- **Haptics** [V]: `cs40l26-vibra 1-0043: Firmware 0x1800d4 rev 7.2.91 running` and its input device; two 500 ms `FF_RUMBLE` effects (strong 0x6000) uploaded through `EVIOCSFF` and played, and both were felt (2026-11-15).
- **Torch** [V]: `white:torch` (`lm3644` at `0-0063`, `led-max-microamp` 50000, `max_brightness` 17) set to 17 and back to 0 by sysfs: the LED lit and went out, seen twice (2026-11-15). One earlier on/off right after the haptics test wasn't noticed; the next two were.
- **Battery** [V]: `max170xx_battery` is there at boot with no overlay (the bus is on by default since [kernel #205](https://github.com/omamobile/linux-omamobile/pull/205)): capacity, voltage, current and temperature read, and status `Charging` on the USB cable at about +0.8 to +0.9 A from a PC port with the charger driver not loaded. The published tree gives the gauge no battery model (its comment on `hsi2c_11` says so), and `charge_full_design` reads 3000000 against the pack's 4950 mAh, so the percentage is the gauge's default model's: it read 100 % at 4.328 V on 2026-11-11, which isn't comparable with a modelled gauge (#761). UPower acted on its level: on 2026-11-13 at 04:25, off the charger, its critical-battery action suspended the phone, and the phone didn't come back from that sleep ([SUSPEND-PLAN](SUSPEND-PLAN.md) §4, [#724](https://github.com/omamobile/omamobile/pull/724)).
- **Also on this boot** [V]: Wi-Fi joined a 5 GHz network at -38 dBm; the GPU at 150-890 MHz through panthor; three cpufreq policies on schedutil; `mem_sleep_default=s2idle` is in `/proc/cmdline` ([kernel #244](https://github.com/omamobile/linux-omamobile/pull/244)) and `/sys/power/mem_sleep` reads `[s2idle] deep`; the RTC is `rtc0` (`s5m-rtc s2mpg14-rtc: registered as rtc0` at 2.6 s, then `setting system clock`), `wakealarm` is there, and the `s2mpg14-pmic` interrupt count stays at 0 while idle ([kernel #243](https://github.com/omamobile/linux-omamobile/pull/243)); `spm_lvl` 5; no NFC device; `running`, no failed units.

## 2026-11-13: display, GPU and CPU DVFS on merged `omamobile`

[Kernel #160](https://github.com/omamobile/linux-omamobile/pull/160) (merged 2026-11-10) and [#157](https://github.com/omamobile/linux-omamobile/pull/157) with [#158](https://github.com/omamobile/linux-omamobile/pull/158) (merged 2026-11-13) booted from `omamobile` itself, at `82f31d3a7` (#158's last commit), on Brett's phone (Samsung UFS 3.1): `7.3.0-rc6-omamobile-push1-g82f31d3a7a35`, the repository's husky config, the pinned clang (`clang-r596125`), `modules-push`, slot B flashed with `bin/omamobile flash`. The initramfs was the one from the 2026-11-01 test set, unchanged (husky packs no modules into it), and `omamobile-device-husky` was 0.1.8, so the kernel was the only change on this boot. Before the flash, slot B's retry count read 2 after one boot, and entering fastboot with `reboot-to bootloader` didn't change it [V].

- **CPU DVFS** [V]: cpufreq-dt with schedutil on three policies: CPUs 0-3 up to 1704 MHz, 4-7 up to 1945 MHz and 8 up to 2294 MHz, the battery current limiter's caps, with boost off (the turbo levels unused). The energy model has its three perf domains (`cpu0`, `cpu4`, `cpu8`) and logs no `EM: invalid perf. state`.
- **Thermal** [V]: big 49, mid 50, little 49 and gpu 50 °C at 52 s, idle.
- **GPU** [V]: panthor renders the session; its devfreq idles at 150 MHz.
- **Display** [V]: gs-decon with the HK3 on DSIM0, `card2-DSI-1` connected at 1344x2992. The HK3's one refused brightness write before `allow_tx` (`sending dcs data 51 02 bc failed: -1`) is still there, as on the test trees. 120 Hz was measured on the test tree with the same code (`husky-test-20261109-t1`, [kernel #160](https://github.com/omamobile/linux-omamobile/pull/160#issuecomment-6748459836)), not again here.
- **The rest of the boot** [V]: the S2MPG14 RTC registers as `rtc0` ([kernel #243](https://github.com/omamobile/linux-omamobile/pull/243)) and `/sys/power/mem_sleep` reads `[s2idle] deep` ([kernel #244](https://github.com/omamobile/linux-omamobile/pull/244)). `tools/phone-smoke` passes every check: Wi-Fi joins (`wlp1s0`, brcmfmac), Bluetooth powers on, the battery charges. The test trees' `No PKTID available` and `exynos-clkout` probe lines are gone ([kernel #235](https://github.com/omamobile/linux-omamobile/pull/235), [#209](https://github.com/omamobile/linux-omamobile/pull/209)). The new error-level lines it lists are the BCM4398's Bluetooth ID lines, brcmfmac's `TxCap blob found, loading` and the HK3 write above.

## 2026-11-09: NFC on the 8 Pro: the pad clock and the controller, two boots on the head of kernel #209

My phone (the Kioxia unit), slot B. Kernel PR [#209](https://github.com/omamobile/linux-omamobile/pull/209) (the `exynos-clkout` match for zuma, plus the `nfc@8` node from #208) was tested at its head, `e9c3fa348` (a8087e225 plus the two optional edits Derek suggested, a DTS comment and a commit message line); the kernel is `7.3.0-rc6-omamobile-push1-ge9c3fa348c8a`, built with my test kernel's config. That head has no HK3 display driver and no PCIe PHY symbol, so these boots had a simple framebuffer, no Wi-Fi and no sound; the phone was driven over USB ssh. Each boot spent one slot B try; the count was refilled to 3 with `fastboot set_active b` before each flash.

The overlay of boot 1 was one local file, `nfc-test.dtso`, not in the repository, added to the usual battery, panel and gauge overlays of my image set (the plain set of boot 2 is the same without it):

```
/dts-v1/;
/plugin/;

&nfc {
	status = "okay";
};
```

- **Boot 1, with the overlay** [V] (uptime 213 s): `nxp_nci_i2c` bound on `2-0008`, `nfc0` present, `pmu-clkout0` enable count 1 and prepare count 1 in `clk_summary`, and a Type 2 (MIFARE) tag read through neard with one URI record (only the shape of the record was looked at, not its content). The one failed unit was my local thermal script, which wants a cpufreq policy this kernel doesn't have.
- **Boot 2, the same kernel with the plain image set (no overlay)** [V] (uptime 205 s): no `2-0008` device and no `nfc0` (the node is in the device tree, disabled), the `exynos-clkout` device bound with its clock registered, `pmu-clkout0` enable count 0 and prepare count 0: nothing is enabled.
- **After the two boots** [V]: the phone went back to the usual image set and was fine (AoC card up, 94 services, Wi-Fi, Hyprland).
- **Not done** [U]: **s2idle with the clkout driver bound** is still open and has to be tested before NFC is turned on in the device package (Derek's note on #209). It is a hang-class test, so it needs someone with the buttons in reach. Card emulation was not tested, and the eSE side (spi_12) is not described and was not touched. omamobile-device-husky 0.1.26 adds the 9a's NFC sleep hook (stops neard's poll loop across a sleep); it is untested on husky and lifts neither the no-NFC-bound rule for the sleep stages nor Derek's clkout note on #209.

## 2026-11-08: a third phone: Samsung 128 GB, UFS 3.1, still locked

A third retail Pixel 8 Pro, offered in [#1](https://github.com/omamobile/omamobile/issues/1). `R3/` below means read-only queries of this phone (`adb shell getprop` while booted, `fastboot getvar all` on the locked bootloader), facts only, no serial, IMEI or MACs. Nothing has been unlocked, flashed or booted on it yet.

- **Identity** [V] (R3/): `husky`, `hw-revision` `MP1.0`, SKU G1MNW, `ro.boot.dtbo_idx` 8, `secure-boot:PRODUCTION`. The SKU and the storage vendor and size are the first phone's.
- **Storage** [V] (R3/ getvar): `storage-vendor:SAMSUNG`, `storage-model:KLUDG4UHGC-B0E1`, `storage-capacity:128 GB`, `storage-protocol:3.1`, `storage-rev:3203`, `storage-power-mode:lanes=2 gear=4 mode=FAST hs_series=SERIES_B`.
- **Starting state** [V] (R3/): GrapheneOS `2026110201`, the security preview of `2026110200` (`CP3A.261005.005`, security patch 2026-11-01), bootloader locked with its own verified boot key (`verifiedbootstate` yellow). Current slot a with `slot-successful:a:yes`, and `slot-unbootable:b:yes`, `slot-fastboot-ok:b:no`, retry count 2 on both: the second phone's starting state with the slots swapped. That is probably what GrapheneOS's 2026-11-06 update left behind (Virtual A/B, once the update merged) [I]. Its updater reported "Device is up-to-date" before the reboot to the bootloader.
- **Patch level** [V] (R3/, `device.conf`): GrapheneOS's security patch, 2026-11-01, is newer than the 2026-10-05 our husky images carry (`AVB_SECURITY_PATCH=2026-10-05`, `OS_PATCH_LEVEL=2026-10`). The second phone started at 2026-10-05, the same as our images, so it didn't meet this. Whether booting the older patch level on slot B matters to the bootloader or Trusty once unlocked is not known [I].
- **Bootloader and modem** [V] (R3/ getvar): `ripcurrent-17.0-15681527` and baseband `g5300i-260604-260807-B-16036236`, both as on the second phone; anti-rollback `ap-ar-ns`, `ap-ar-s`, `gsa-bl1-ar` and `gsa-fw-ar` all 3; `unlocked:no`, `off-mode-charge:1`.
- **Partitions** [V] (R3/ getvar): `boot`, `vendor_boot` and `vendor_kernel_boot` 64 MiB, `init_boot` 8 MiB, `dtbo` 16 MiB, `modem` 200 MiB, `efs` 64 MiB, `persist` 128 MiB, `super` 7.95 GiB and `userdata` 117,744,685,056 bytes, all as on the first phone.
- **OEM unlocking** [V]: allowed in Developer options (switched on, not greyed out). No SIM (`gsm.sim.state` `ABSENT`).
- **GrapheneOS cuts USB data while the phone is locked** [V]: after `fastboot reboot`, no USB device showed up on the host until the phone was unlocked with its PIN; adb was back at once after that. Expect to unlock it after each reboot into GrapheneOS. Which of its USB-C port settings does this was not checked [I].
- **fastbootd** [V]: `fastboot reboot fastboot` on the locked phone reached fastbootd (`is-userspace:yes`), and `fastboot reboot` from there went back to GrapheneOS on slot a.

## 2026-11-05: idle-state and power-domain overlays that reboot-looped the phone

Lef's phone (Kioxia unit), slot B, while looking for the cause of a ~520 mA idle draw with the screen off. I tested two bring-up overlays; every kernel flashed with either of them reset the phone hard about 8 to 40 s after boot (no pstore, no panic text). My first note called the idle-state boot stable; it was not (the temperature log stopped after a minute and I had already flashed the next build).

- **Kernels** [V]: `g65c974eb3063` (`power-c2-test`: the three `idle-states` from stock's DT switched on for all nine CPUs, `cpu-idle-states` on each), `g4ce060268fea` (plus `power-pd-test`: 13 power domains enabled for genpd), `g1f109674c767` (plus status-only nodes for g3d, embedded_g3d, dpub, dpuf0/1, aoc and hsi0/1).
- **Not established** [unknown]: which of the two overlays (or the PMU regmap range additions) caused the resets. Turning C2 off on all nine cores at runtime about 7 s after boot did not stop them. The last kernel's `pm_genpd_summary` showed g3d, embedded_g3d, dpub, dpuf0/1, aoc and hsi1 `off-0` and hsi0 `on` while the phone still answered over SSH; what that means is corrected below.
- **Correction, 2026-12-24** [V, source]: this entry used to say the status bit the gs101 driver reads does not mean "powered" on zuma. That was a guess from the phone still running; nothing measured it. Google's `flexpmu_cal_local_zuma.h` reads the same bit (bit 0 of the register 4 bytes above CONFIGURATION). And the status-only nodes were not read-only: no device used them, and genpd's `sync_state` powers off a powered domain that has no consumer, with `pd_ignore_unused` on the command line too (measured on the Pixel 6 Pro in [linux-omamobile#9](https://github.com/omamobile/linux-omamobile/pull/9#issuecomment-6440306517)). So `off-0` in that summary can be genpd's own power-off. Whether they really lost power, and whether that is what reset that kernel, is not known [unknown]; the first kernel reset without any domain enabled. To read what the bootloader left on, look at each domain's `active_time` in debugfs (0 means it was off at probe and has not been on since), and never enable a domain node unless every running block that needs it is its consumer.
- **Recovery** [V]: I did not write to any partition while it was resetting. I held Volume Down + Power to reach fastboot (slot B current, successful yes, retry 2 left at that point, A unbootable), and `bin/omamobile flash` wrote boot, init_boot, vendor_boot, vendor_kernel_boot and dtbo to slot B with the original overlay set (without `power-c2-test` and `power-pd-test`; kernel `g1f109674c767`). It booted and stayed up.
- **Lessons**: wait at least 3 minutes and read `/proc/uptime` after every flash before trusting a boot; no more power-domain overlays without a plan (gs101 needs the DTZPC handling, as Derek said on [#472](https://github.com/omamobile/omamobile/pull/472)).

## 2026-10-31: Wi-Fi

Wi-Fi works on a test kernel, [kernel #156](https://github.com/omamobile/linux-omamobile/pull/156) (it was a draft, stacked on #153, #143 and #56; closed on 2026-11-09 because its commits landed through [#187](https://github.com/omamobile/linux-omamobile/pull/187), and the open gaps below stay in these notes), at `f47c5bd34` on greenbrettmichael/linux-omarchy-mobile `omamobile-zuma-husky-wifi`, with the repository's husky config (`CONFIG_PHY_ZUMA_PCIE=m` is in #214), `modules-push` and the firmware from [#214](https://github.com/omamobile/omamobile/pull/214). The phone joins its network at boot through NetworkManager. #156 has since been rebased to `717fba4f`; the only change is #143's join-parameter struct (`chanspec_list[1]` to `chanspec_list[]`). The phone joined at boot on that head too, as part of the display test kernel (tag `husky-test-20261031-d3`, which contains `717fba4f`), on 2026-10-31.

- **The chip** [V]: a BCM4398 D0 (chip `0x4398` rev 3, PCI `14e4:4444`) on pcie_1, one Gen3 lane, as on stock.
  - Its backplane is Broadcom's newer NCI interconnect (socitype 6), not AI. #156 ports enough of Google's `nciutils.c` to brcmfmac to find the cores and run the ARM.
  - The firmware is stock's 24.100.671.86.2 (shared-memory API 9).
- **Power and pins** [V, `R/` live DT]: WL_REG_ON is `gph3-4`, PERST `gph3-0`, CLKREQ `gph3-1`, dev_wake `gph3-5` and host_wake `gpa5-1` (FAR_ALIVE). BT_REG_ON (`gpn8-0`) isn't wired yet.
- **The PCIe PHY** [V, `G/`]: zuma's Gen3 PHY is not gs201's, so #156 adds its own driver from stock's tables, and releases the PHY's isolation through the PMU (0x3ec8). The host is gs201's driver with a zuma compatible.
- **The firmware files** [V, the first husky's stock log]: stock loads `fw_bcmdhd.bin_4398_d0`, `bcmdhd_clm.blob_4398_d0` and `bcmdhd_txcap.blob_4398_d0` by chip revision.
  - It picks the NVRAM by the hardware SKU: `bcmdhd.cal_MMW` on this phone.
  - `tools/extract-vendor-firmware -d husky -s SKU` (#214) does the same from the owner's own image.
- **What brcmfmac needed** [V]:
  - `event_msgs_ext`, a 4-entry band list, escan v3, v114 BSS info, and the versioned join without firmware supplicant;
  - control buffers at the lowest packet IDs;
  - D2H items read only after the firmware's checksum and epoch say they're finished;
  - the 4389's host-side 802.3/LLC TX header (without it the firmware trapped in `txq_hw_fill`);
  - a wait for the firmware's boot interrupt before reading its shared address.
- **Reloading** [V]: the chip's always-on domain keeps the firmware's state across WL_REG_ON, FLR and a PMU watchdog. A second load got no boot interrupt until the phone rebooted.
  - #156 makes the firmware trap before release (doorbell 7, `0xdead0002`, as bcmdhd's `DHD_DONGLE_TRAP_IN_DETACH`).
  - Since then, `brcmfmac` reloads and `pcie_gs201` + `brcmfmac` reloads reconnect in 17–18 s.
- **Throughput** [V]: on 2.4 GHz at -44 to -46 dBm (216 Mbit/s receive rate), 108–132 Mbit/s down over five 50 MB downloads from Cloudflare, and 58–73 up; 11 ms to 1.1.1.1, with no loss. A Pixel 9 gets about 95 down on the same network. That's on `husky-test-20261101-e1`, 2026-11-01, over a Gen3 x1 link with INTx: all the Wi-Fi interrupts land on CPU0, which was 22–48 % busy at 132 Mbit/s, so INTx isn't the limit at these rates. Earlier test kernels got 50–87 down and 47–70 up. The scan sees 5 GHz networks; none was joined yet.
- **Not done** [V]:
  - P2P: `brcmf_p2p_create_p2pdev: timeout occurred` at load, since the firmware never confirms the P2P device interface. Station mode doesn't need it.
  - A reload after a real firmware crash, which can't take the trap, is untested.
  - Bluetooth.
- **Power save** [V]: the trade behind `wifi.powersave=3` in omamobile-device-husky 0.1.15 ([#836](https://github.com/omamobile/omamobile/pull/836)). Battery current with the cable out and the screen off, 2026-11-14, six steps of about 4 minutes (16 readings each): step medians 537, 541, 532 and 543 mA with it off, 509 and 508 mA with it on, so about 30 mA less with it on. 200 pings at 0.2 s from the desktop, off, on, off again: average 2.26, 2.52 and 2.27 ms, maximum 5.8, 71.2 and 6.1 ms, no loss. So power save adds an occasional spike of up to about 71 ms.
- **Power save from the package** [V]: on 2026-11-18, right after `pacman -U` of the #836 package a reconnect still gave `Power save: off` until `nmcli general reload conf` and a reconnect, then `Power save: on` ([#836 run](https://github.com/omamobile/omamobile/pull/836#issuecomment-6973367876)). [Later the same day the phone rebooted on 0.1.15 and `iw` read power save on](https://github.com/omamobile/omamobile/pull/880#issuecomment-6985098159).
- **Lesson** [V]: a raw `/dev/mem` read of the Wi-Fi chip's BAR0 while it was in a bad state hung the phone, which panicked and rebooted. Don't read the endpoint's BARs from userspace.

## 2026-10-31: a second phone: Kioxia 256 GB, UFS 4.0

A second retail Pixel 8 Pro, first run through the same read-only steps. `R2/` below means read-only queries of this phone (`adb shell getprop` while booted, `fastboot getvar all`, the fastboot screen), facts only, no serial, IMEI or MACs. The kernel is `omamobile` at `1c5ba1aa2` unless noted.

- **Storage differs from the first phone** [V] (R2/ getvar): `storage-vendor:KIOXIA`, `storage-model:THGJFJT1E45BATPC`, `storage-capacity:256 GB`, `storage-protocol:4.0`, `storage-rev:0300`, `storage-power-mode:lanes=2 gear=4 mode=FAST hs_series=SERIES_B`. The device reports the UFS spec version `0x0400`, `manufacturer_id=0x0198`, `ufs_features=0xB3` in sysfs (`device_descriptor/`), and a `raw_device_capacity` of `0x1DCBC000` 512-byte blocks (499,892,224); `sda` shows 499,490,816 sectors, 401,408 fewer, and that difference was not looked into [I]. The first phone is Samsung 128 GB, UFS 3.1: same link shape, different vendor and spec version.
- **The U2 probe passes on it** [V] (UFS-PLAN U2: `omamobile.ufs-probe` and `omamobile.initramfs` on the command line, no hand-over to Arch, nothing written to UFS). The existing driver brings the link up 0.28 s into boot (`exynos-ufshc 13200000.ufs: Power mode changed to : FAST series_B G_4 L_2`); SCSI sees `KIOXIA THGJFJT1E45BATPC 0300` on three well-known LUNs and four disks, 62 partitions: `sda` has 34 (`persist` is `sda1`, `userdata` is `sda34`), `sdb` and `sdc` are the boot LUNs with 12 each (`bl1`, `pbl`, `bl2`, `dram_train`, `abl`, `bl31`, `tzsw`, `gsa`, `gsa_bl1`, `ldfw`, `dpm`, `gcf`), `sdd` has `devinfo`, `pinfo`, `blenv` and `mfg_data`. The storage guard held: the allowlist was `boot_b init_boot_b vendor_boot_b vendor_kernel_boot_b dtbo_b userdata`, the whole-disk node `/dev/sda` was removed, and only those six partitions were writable. Both watchdogs said "watchdog inactive, reset disabled" and the phone stayed up.
- **dmesg lines seen** [V]: `exynos-clkout … probe … failed with error -22` and the `vdd-hba`/`vccq`/`vccq2` supply lines from `ufshcd_populate_vreg` ("assuming enabled"), also present on the first phone, per its owner: zuma's PMU is not in `clk-exynos-clkout`'s match table, and the device tree does not describe UFS's rails yet.
- **Revision** [I]: the fastboot screen reads `Product revision: husky MP1.0 B1`, which may be the silicon revision. The live `/proc/device-tree/soc_compatible` holds both `B0_FOPLP` and `B1_FOPLP` (product_id 0x9865, major 1, minor 0 and 1, pkg_mode 0), exactly as on the first phone, so it cannot tell them apart (it is the property our own DTB carries); the chip-ID block would, and no zuma chip-ID driver is bound yet.
- **Starting state** [V] (R2/): GrapheneOS `2026102101` (`CP3A.261005.005`, security patch 2026-10-05), bootloader locked with its own verified boot key, current slot b and `slot-unbootable:a:yes`: what a GrapheneOS update leaves behind, as on raven. Bootloader `ripcurrent-17.0-15681527` and baseband `g5300i-260604-260807-B-16036236` (the first phone had `…250605-250630…`), anti-rollback `ap-ar-ns`, `ap-ar-s`, `gsa-bl1-ar` and `gsa-fw-ar` all 3, `hw-revision` `MP1.0`, `ro.boot.dtbo_idx` 8, `boot`, `init_boot`, `vendor_boot`, `vendor_kernel_boot` and `dtbo` the same sizes as the first phone, `userdata` 0x3935215000 bytes. GrapheneOS's own signed `flash-all.sh` for the same version (read, not guessed: it flashes the same bootloader to both slots, forces slot A, radio to slot A, erases `userdata`) put it back on slot A, which then booted and showed `slot-successful:a:yes`, `slot-unbootable:a:no`, with slot B free. It needs an unlocked bootloader, and the bootloader was not locked again.
- **U4 on it** [V]: the signed development channel (39 packages, `omamobile-device-husky` 0.1.1) and Omarchy 4.0.6 stable, `tools/install-phone` with `--bootloader-slots-match ripcurrent-17.0-15681527`: boots, SDDM logs in, Hyprland and the Omarchy shell run, the lock screen shows. First boot hit #188: the clock started at 2026-10-18 and gpg skipped the release key (`key 8632C8075EB94673 was created 8 days in the future`); setting the clock over ssh and `pacman-key --populate omamobile` fixed it. `tools/phone-smoke` passes every required check (boot, storage guard, root, kernel health, USB gadget, session).
- **The display goes off about 43 s into the session; it is the lock screen's idle blank, and Power wakes it** [V]: Omarchy's lock service (`plugins/lock/Service.qml`) has an `idleBlankTimer` that runs `omarchy-brightness-display off` while the session is locked and idle, whose `off` branch is `hyprctl dispatch 'hl.dsp.dpms({ action = "disable" })'`. Caught with kernel audit watch rules on `omarchy-brightness-display` and `hyprctl`: the script ran at uptime 1100.657 s, `hyprctl` 26 ms later, and the DRM connector read `disabled`/`Off` by 1101.4 s (43.2 s after `systemctl restart sddm`). By hand the same dispatch with `action = "enable"` brings the display back at once and it stays on. On the test tag below, pressing Power wakes the blanked screen, and so does a tap on it (both reported by the phone's owner), and the key reaches the system (`KEY_POWER`); the lock screen then took a swipe up and the on-screen PIN pad by touch and unlocked (`unlocked` in the lock service's log). The `omamobile` head (`1c5ba1aa2`) has no `gpio-keys` node in `zuma-husky.dts` (the test tag has one, from #148), so on the head kernel no key can wake a blanked screen and there is no touch either [V: the device trees]; that is probably why the first boots looked like a dead panel [I]. Hyprland's log has `CDRMRenderer(drm): Can't create renderer, no matching devices found` and `drm: Failed to update renderer state … on applyCommit` from start-up on (the DRM device is `simple-framebuffer`, `/dev/dri` has only `card0`); the first DPMS enable after a disable worked regardless, so these lines are not what blanks it. Why the blank fires at about 43 s and not 5 s after the lock is not known [I].
- **Test tag `husky-test-20261031-c6`** (greenbrettmichael/linux-omarchy-mobile, kernel `7.3.0-rc6-omamobile-push1-gc7a0b2ef2f66`, the repository's husky config unchanged, then `modules-push` and a reboot) [V]: `dmesg | grep salixp` shows `sysinfo fw 0083 cxver ffff`, `afe cfg 03 cx 03 panel 03`, `sense echo yes events 2` and an input device `SALIXP Touchscreen`; the raw events of two rounds of hand taps (top-left, top-right, bottom-left, bottom-right, centre) decode to corners at x 57 to 1255 of 0..1343 and y 37 to 2962 of 0..2991, axes not swapped or flipped; `gpio-keys` gives `KEY_VOLUMEUP`, `KEY_VOLUMEDOWN` and `KEY_POWER`. If the modules are brought up by hand before a reboot, `acpm-protocol` can probe before `exynos-mailbox` (`no mailbox channel (-EPROBE_DEFER), skipped`, `16 channels, 0 usable`) and `salixp` then fails with `-ENODEV: enabling vdd`; after a reboot with the modules installed it says `16 channels, 16 usable` and the touch driver binds at about 3.7 s.

## 2026-10-31: the touchscreen

Touch works on a test kernel, [kernel #153](https://github.com/omamobile/linux-omamobile/pull/153) (in review, stacked on #148). The test booted the U4 Omarchy image from `userdata` ([UFS-PLAN](UFS-PLAN.md)), with U4's kernel config.

- **The controller** [V, `R/` live DT]: an ST FTM5 (SALIXP, chip id `36 40`, firmware `0083`) on HSI0's USI2 SPI at `0x111d0000`.
  - It runs at 10 MHz with manual chip select, as stock's `fts` node.
  - Its attention line is `gpn0-0` (CUSTOM_ALIVE) and its reset is `gpp21-2` (PERIC1).
  - The panel is 1344 × 2992.
- **Its rails** [V, `R/` live DT]: the main PMIC's (S2MPG14) LDO25M at 1.8 V and LDO4M at 3.3 V. The firmware leaves both off, already at those voltages.
  - The PMIC sits behind ACPM, so #153 adds ACPM and its mailbox too.
- **Its clock** [V, `G/` CMUCAL tables]: the bootloader leaves USI2 at 399.36 MHz (PLL_SHARED2 / 2).
  - zuma had no clock driver, so #153 adds one: it describes the path from CMU_TOP to USI2.
  - It writes only USI2's divider and gates.
- **The scan echo** [V]: after the scan command, husky's firmware first reports a forced calibration (`43 05 01`), then echoes the command about 60 ms later.
  - The `salixp` driver gave up after 50 ms. #153 waits up to stock's 2.5 s and stops at the echo.
  - The touchscreen registers 3.8 s into the boot.
- **Orientation** [V, tag `husky-test-20261031-c5` on greenbrettmichael/linux-omarchy-mobile]: stock's node inverts both axes, but `salixp` already reports in the panel's orientation.
  - With stock's inversion, taps came in rotated 180°: a tap at the top-left read (1191, 2824).
  - Without it, a tap at the top-left reads (87, 144) of 1343 × 2991.
- **In Omarchy** [V]: Hyprland lists the touchscreen (`salixp-touchscreen`). The lock screen's PIN pad takes the keys that are touched, and the phone unlocks by touch. A touch wakes the screen.
- **Which units ran it, on which tag** [V]: the first unit ran `husky-test-20261031-c5` (the orientation check above); the Kioxia unit (Lef's) ran `husky-test-20261031-c6` on 2026-10-31 (`salixp` lines, corner taps decoded from `/dev/input/event1`), and Brett's `salixp` lines and corners matched it. Not recorded here: a run of the merged `main` kernel on a stock tree by either unit (unknown; a boot of the current `main` tag with the corner-tap check would settle it).

## 2026-10-30: the buttons

Power and volume work through `gpio-keys` on a test kernel, the U4 kernel plus [kernel #148](https://github.com/omamobile/linux-omamobile/pull/148) (in review). The test booted the U4 Omarchy image from `userdata` ([UFS-PLAN](UFS-PLAN.md)), with U4's kernel config.

- **The pins** [V, `R/` live DT]: power on `gpa4-0` (pull-up), volume down on `gpa4-1` and volume up on `gpa6-2`. All are active low, in the EINT function, and wake-up sources.
- **The ALIVE pin controller** [V, `R/` live DT]:
  - It is at `0x154d0000`, controller 0 of the driver's zuma data, with ten banks (gpa0–gpa4, gpa6–gpa10).
  - Each of its 50 pins has its own GIC interrupt, SPI 10–59 in pin order, level high, through a wake-up interrupt controller like Tensor G4's.
  - zuma's upstream device tree had no ALIVE node, so #148 adds it.
- **Events** [V, tags `husky-test-20261030-b` and `-b2` on greenbrettmichael/linux-omarchy-mobile]: a reader on `/dev/input/event0` (`gpio-keys`) logged a down and an up event for each press of volume down (`KEY_VOLUMEDOWN`), volume up (`KEY_VOLUMEUP`) and power (`KEY_POWER`).
- **In Omarchy** [V]:
  - A short press of power locks and darkens the screen, and the next one wakes it (omamobile-keys).
  - Volume does nothing visible yet, since there is no sound card.
- **The driver's `irq number not available`** [V]: once ALIVE was described, the zuma pinctrl data ran the GPIO EINT setup on ALIVE, whose banks are all wake-up EINTs, and it logged this line at every boot. #148 drops that setup from ALIVE, as gs101 does, and test `-b2` logs no such line.
- **Which units ran it, on which tag** [V]: the first unit ran `husky-test-20261030-b` and `-b2`; the Kioxia unit (Lef's) ran `husky-test-20261031-c6` on 2026-10-31 (volume up, volume down and power each logged a press and release on `/dev/input/event0`, in two rounds). Not recorded here: a run of the merged `main` kernel (unknown).

## 2026-10-21: stage 0, part 4: root capture, backup, and how ABL picks the DTB

Root for the capture: the stock `init_boot` from the CP3A.261005.005 OTA, extracted with `payload-dumper-go` 2.1.0 (hashes checked against the signed payload) and patched with Magisk v31.0, the first release with Android 17 support. It was flashed to **`init_boot_b` only**, with slot B booted. Slot A was not written. The capture and backup were read-only (`su -c cat`), into `~/android/reference/husky-root-*` (never the repository).

- **Backup** [V]: all 60 partitions except `userdata`, `super` and the whole LUNs, about 1.5 GB. Each was hashed on the phone before and after the copy and on the laptop, and all three matched for every partition, at full size. Calibration first: `efs`, `efs_backup`, `persist`, `modem_userdata`, `devinfo`, `pinfo`, `mfg_data`, `trusty_persist`, `trusty_userdata`, `fips`, `frp`, `misc`, `blenv`.
- **Base DTB selection: not `/soc_id`** [V]. The four base DTBs in `vendor_kernel_boot` (none in `vendor_boot`; no `dt_table` header) have no `/soc_id` property, unlike gs201's. Instead each has a `/soc_compatible` node whose children carry `product_id = <0x9865>`, `major`, `minor` and `pkg_mode`: DTB 0 A0 FOPLP, DTB 1 A0 IPOP (`pkg_mode` 1), DTB 2 B0 + B1 FOPLP, DTB 3 B0 IPOP. ABL passes DTB 2 to this phone (live DT `/soc_compatible`: B0 and B1 FOPLP). So `bin/omamobile`'s `SOC_IDS` (one copy per `/soc_id` rewrite) doesn't fit zuma. It needs a `/soc_compatible`-based key (for example `SOC_COMPATIBLE="b0-foplp:0x9865:1:0:0 b1-foplp:0x9865:1:1:0"`). The phone's exact revision (B0 or B1) is [I].
- **Board dtbo: entry 8 of 19, `board_id 0x40206`, `board_rev 0x10000`** [V] (factory `dtbo.img` parsed; `androidboot.dtbo_idx = "8"` on Android 17).
- **Root `#address-cells = <2>`, `#size-cells = <1>`** [V], as on gs201 and gs101: 12-byte `reg` entries.
- **RAM banks** [V]: `0x80000000`, `0x880000000`, `0x900000000`, `0x980000000`, `0xa00000000`, `0xa80000000`, 2 GiB each (12 GiB). `reserved-memory` has 51 children: **30 fixed with `no-map`** (among them `gsa@90200000`, `tpu_fw@93000000`, `aoc@94000000`, `xhci_dma_dram@97000000`, `abl@f8800000`, `bldr_log_reserved@fd800000`), **7 fixed without `no-map`** (`ect_binary`, `ramoops_mem@fd3ff000`, the three `cp_rmem` regions, `cp_aoc_rmem`, `seclog_mem`) and **14 dynamic pools** placed by `size`/`alloc-ranges` (camera, faceauth, video codec, TUI). **The fixed DRAM ones must be copied from the live DT into the board DTS**; BRINGUP-M1 says which made it.
- **`/ect`** [V]: `parameter_address = <0x90000000>`, `parameter_size = <0x14000>` in the live tree, as on gs201. Stock's four base DTBs carry `parameter_size = <0x53000>`, which ABL rewrites at boot; our base DTB carries the base value.
- **Console** [V]: `uart0 = "/uart@10870000"`. Stock boots `console=ttynull`. The earlycon address for `VENDOR_CMDLINE` is `0x10870000` [I, from the alias; check the node's compatible].
- **Stock command line** [V]: `clk_ignore_unused`, `kvm-arm.mode=protected`, `bootconfig`, `androidboot.hardware.cpu.pagesize = "4096"`.
- `debugfs` summaries (clk, regulator, pinmux) are empty on the user build [V].
- **Rolled back** [V]: the stock `init_boot` (SHA-256 `c319cbae…`, checked before flashing) went back to `init_boot_b` (fastboot `OKAY`), then `--set-active=a`, and stock booted from `_a`. The bootloader refuses `fastboot fetch init_boot_b` ("Command failed"), so the write can't be read back from fastboot; that needs root on a booted slot [I].

## 2026-10-21: stage 0, part 3: stock on slot A, both slots matched

The full OTA `husky-ota-cp3a.261005.005` (Android 17, 2026-10-05; SHA-256 checked against Google's list) was sideloaded twice from recovery, which is Google's own way to make both Pixel 8 slots bootable. Pass 1 installed to A, pass 2 to B, and then `fastboot --set-active=a`.

- **Both slots: CP3A.261005.005, bootloader `ripcurrent-17.0-15681527`** [V]. Each slot was read from Android while it was the running slot (`ro.boot.slot_suffix`, `ro.build.id`, `ro.bootloader`). That is the confirmation `tools/install-phone --bootloader-slots-match ripcurrent-17.0-15681527` asks for.
- **Stock now runs from slot A** [V] (`_a` after `fastboot reboot`). `--set-active=a` reset A to `slot-successful:no`, `slot-retry-count:3`; it boots normally.
- The full OTA has no `pre-build` (`ota-type=AB`, `pre-device=husky`) [V], so it applied over the older Android 16 build. Anti-rollback only moves forward, so builds before CP3A.261005.005 are now off-limits on this phone [I].

## 2026-10-21: stage 0, part 2: `fastboot getvar all`

Read-only, from the bootloader; facts only (no serial, `soc-id` or storage serial).

- **`product:husky`, `hw-revision:MP1.0`, `secure-boot:PRODUCTION`, `unlocked:yes`** [V].
- **Only the current slot's bootloader is reported**: `current-slot:b`, `version-bootloader:ripcurrent-16.3-13642541`, with no per-slot `version-bootloader-a/b` [V]. Both slots are marked `slot-successful:yes`, `slot-unbootable:no`, retry count 2 [V]. So slot A holds a bootable build, but which bootloader is on it is unknown. This is the case `tools/install-phone` handles with `--bootloader-slots-match` after the other slot has been checked.
- **Anti-rollback counters 3** (`ap-ar-ns`, `ap-ar-s`, `gsa-bl1-ar`, `gsa-fw-ar`) [V]. Flashing a factory image with a lower rollback index than these is what bricks; only this build or newer.
- **Baseband `g5300i-250605-250630-B-13713258`** [V]: the S5300 modem family, like cheetah's [I].
- **Partition sizes** [V]: `boot`, `vendor_boot` and `vendor_kernel_boot` 64 MiB each, `init_boot` 8 MiB, `dtbo` 16 MiB, `vbmeta` 64 KiB, `pvmfw` 1 MiB, `modem` 200 MiB; `super` 7.95 GiB; `userdata` 117,744,685,056 bytes (109.7 GiB). `persist` 128 MiB f2fs; `efs` and `efs_backup` 64 MiB f2fs; `modem_userdata`, `trusty_persist` and `metadata` 64 MiB; `trusty_userdata` 128 MiB. The dynamic partitions are listed for slot B only (`system_b`, `system_dlkm_b`, `system_ext_b`, `product_b`, `vendor_b`, `vendor_dlkm_b`) [V], consistent with stock running from B.
- **UFS**: Samsung, UFS 3.1, 2 lanes, HS-G4 Series B [V] (`storage-*`).

## 2026-10-21: stage 0, part 1: a retail Pixel 8 Pro (stock, bootloader unlocked)

### Identity

- **husky, zuma, MP1.0** [V] (R/ `ro.product.device`, `ro.boot.hardware.platform`, `ro.boot.hardware.revision`). `ro.soc.model` Tensor G3. SKU G1MNW [V].
- **Nine CPUs in three clusters** [V] (R/ `/proc/cpuinfo`): four CPU part 0xd46 (Cortex-A510), four 0xd4d (Cortex-A715) and one 0xd4e (Cortex-X3).
- **12 GiB Samsung LPDDR5, 128 GB Samsung UFS** at `13200000.ufs` [V] (R/ `ro.boot.hardware.ddr`, `.ufs`, `ro.boot.boot_devices`). `MemTotal` is 11,827,196 kB.

### Bootloader and build

- **Stock build BP3A.250905.014** (Android 16, security patch 2025-09-05), **bootloader `ripcurrent-16.3-13642541`** [V] (R/). `ripcurrent` is zuma's bootloader family name [I]. The matching factory image is `husky-bp3a.250905.014` [I]: check its `android-info.txt` against this bootloader before relying on it.
- **Unlocked** [V] (R/ `ro.boot.flash.locked` 0, `vbmeta.device_state` unlocked, `verifiedbootstate` orange).
- **Stock is running from slot B** [V] (R/ `ro.boot.slot_suffix` `_b`). That conflicts with the project's model (stock on slot A, ours on slot B; CONTRIBUTING §3.1). Before any write, stock has to be on slot A, with the same bootloader version on both slots (`tools/install-phone` refuses otherwise). Which slot holds what, and whether slot A carries the same bootloader, needs `fastboot getvar all` (next step).
- `ro.boot.dtbo_idx` is 8 [V] (R/). The `board_id`/`board_rev` of that entry need the factory `dtbo.img` [I].

### Partitions

[V] (R/ `/dev/block/by-name`), four LUNs `sda`–`sdd`:

- **Slotted boot images: `boot`, `init_boot`, `vendor_boot`, `vendor_kernel_boot`, `dtbo`**, the same five as cheetah. So `BOOT_IMAGES="boot init_boot vendor_boot vendor_kernel_boot dtbo"`.
- **Other slotted partitions**: `abl`, `bl1`, `bl2`, `bl31`, `pbl`, `gsa`, `gsa_bl1` (new against gs201 [I]), `gcf`, `ldfw`, `tzsw`, `dram_train`, `dpm`, `modem`, `pvmfw`, `vbmeta`, `vbmeta_system`, `vbmeta_vendor`.
- **Not slotted**: `persist`, `efs`, `efs_backup`, `modem_userdata`, `devinfo`, `mfg_data`, `pinfo`, `fips`, `frp`, `klog`, `blenv`, `misc`, `metadata`, `trusty_persist`, `trusty_userdata`, `ufs_internal`, `super`, `userdata`. The backup set for CONTRIBUTING §3.3 adds `pinfo`, `trusty_persist` and `trusty_userdata` to cheetah's list [I].

### Mainline and community status

- **Upstream has no zuma** [V] (U/ `arch/arm64/boot/dts/exynos/google/`: only `gs101*`). Our kernel (`linux-omamobile`) has no zuma branch either [V] (`omamobile`, `omamobile-int` only).
- **No postmarketOS port** for shiba, husky or akita [V] (P/: the Google devices are blueline, flame, oriole, raven, bluejay and the Chromebooks, plus `soc-google-gs101`).
- So zuma starts from gs201 as the pattern and G/ as the register reference (CONTRIBUTING §5.2; derekross's guidance in #1: SoC dtsi, clocks and pinctrl, then a minimal `zuma-husky.dts` aimed at first light).

### Still needs a phone

1. ~~`fastboot getvar all`~~ (part 2) and ~~stock on slot A with matching bootloaders~~ (part 3).
2. ~~Root capture and backup~~ and ~~the dtbo entry~~ (part 4).
3. The exact silicon revision (B0 or B1), from a kernel log line or Google's GPL kernel's `soc_compatible` handling.

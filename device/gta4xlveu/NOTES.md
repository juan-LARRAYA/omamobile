<!-- SPDX-License-Identifier: MIT -->
# Samsung Galaxy Tab S6 Lite (2022 Wi-Fi, `gta4xlveu`) bring-up notes

One owner's Samsung Galaxy Tab S6 Lite (2022 Wi-Fi, `SM-P613`), newest first.
Everything here ran on that one tablet, on a kernel outside linux-omamobile
([Kernel](#kernel)). No serial numbers, addresses, network names or account
names are quoted. Raw captures and partition copies stay off the repository.

This is not the 2020 tablet of the same name (`SM-P610`, Exynos 9611,
[gta4xlwifi](../gta4xlwifi/NOTES.md)): the SoC, PMICs, Wi-Fi and audio codec
differ, and images must not be exchanged. The LTE model (`SM-P619`) has not
been tested.

Android calls the device `gta4xlveu`; the board device tree's compatible is
`samsung,gta4xlve`.

## What works, 2026-12-24

"Owner" means the owner saw, heard or did it on the tablet.

| Part | Hardware | Result |
| --- | --- | --- |
| Boot | Samsung ABL, Android boot header v2 | Starts from `boot` without a computer, cold start included (owner) |
| Root | ext4 `omamobile-root` on `userdata` (`sda31`) | Arch Linux ARM with Omamobile's packages, 899 installed |
| Display | HX83102 controller, BOE TV104WUM panel, 1200x2000 at 60 Hz | Works through msm/dpu |
| GPU | Adreno 618 | freedreno, OpenGL ES 3.2, Arch's Mesa 26.3.3 |
| Session | Hyprland 0.57, `omamobile-shell` 0.2.181 | Home screen, gestures, apps, on-screen keyboard (owner) |
| Touch | Himax HX83102E on SPI | 774 moves over 16 contacts, none invalid or out of bounds |
| S Pen | Wacom W9021, I2C `0x56` | Pointer, pressure, hover and side button; tilt is not passed on |
| USB network | NCM gadget | Works, but the link can drop, see [Known problems](#known-problems) |
| Wi-Fi | WCN3990 family, `ath10k_snoc` | 5 GHz WPA2, DHCP, HTTPS at about 14 MB/s, own MAC address |
| Bluetooth | WCN3991 | Pairing and A2DP playback (owner); calls not tested |
| Speakers | 2x TI TAS2562 | Both sides heard (owner); 16-bit samples only |
| Microphone | WCD938x, main microphone | Voice clear (owner); the second microphone is not exposed |
| Front camera | GalaxyCore GC5035 | Live picture (owner); no colour calibration |
| Battery | SM5714 gauge | Level, voltage and temperature read |

Not working or not tested: rear camera (Samsung S5K4HA), headset jack, suspend
(turned off by the device package), sensors and rotation, GNSS, microSD, USB
host, palm rejection, long sessions. Charging is
[not managed by Linux](#known-problems).

Not fitted, from published sources rather than a teardown:

- camera flash and NFC: "No" in [Samsung's SM-P613 specifications](https://www.samsung.com/ae/business/tablets/galaxy-tab-s/galaxy-tab-s6-lite-gray-64gb-sm-p613nzaaxsg/);
- fingerprint reader: "no" in [teltarif's data sheet](https://www.teltarif.de/tablet/samsung/galaxy-tab-s6-lite-2022/);
- cellular: only the SM-P619 has LTE (same data sheet);
- vibration motor: a [Samsung community answer](https://r2.community.samsung.com/t5/Tablets/No-vibration-option-in-Galaxy-Tab-s6-lite/td-p/9710609)
  says the Tab S6 Lite has none.

The stock device tree still has vibrator, flash LED and NFC nodes. They do not
show that the parts are fitted.

## Boot chain and what is on the tablet (CONTRIBUTING.md §3.1)

- Single-slot (non-A/B), dynamic partitions (`super`), Download Mode with
  Heimdall or Odin. Bootloader `P613XXS8CYE1`, unlocked.
- **The bootloader also has fastboot**, reached with `fastboot reboot bootloader`
  from the recovery's fastbootd: [record](#2026-12-24-bootloader-fastboot). Only
  queries have been tried. Every flash so far used Heimdall.
- **This is a §3.1 event, recorded here:** the tablet was flashed during
  development before it had an entry in CONTRIBUTING.md and without this
  project's tools. `boot` and `dtbo` were written with Heimdall in Download Mode
  and `userdata` was replaced. None of it was approved by the project.
- **Stock Android is not on the tablet.** It ran an unofficial LineageOS build
  before this port; its recovery is still installed, and is the way back in use.
- `recovery`, `vbmeta` and `vbmeta_system` were not written by this port.
- **The backup is not complete.** Before the first mainline flash, 70 of the 74
  partitions other than `userdata` and `super` were copied off the tablet and
  checked with checksums on both sides. The copy went by name, so partitions
  that share a name were missed: `sdc1`, `sdc2` (the second `xbl` and
  `xbl_config`), `sdd3` and `sde36` (`pad`). The `boot` in that copy is an
  earlier experiment, **not stock**.
- The matching stock firmware was downloaded and checked once, but the archive
  has since been deleted. A return to stock has not been rehearsed.
- After the first start from `userdata`, `dtbo`, `recovery`, `vbmeta`,
  `vbmeta_system`, `modemst1`, `modemst2`, `fsg`, `fsc`, `persist` and `efs`
  still matched. `rmtfs` runs with `-r`, so modem writes stay in RAM.
- The descriptor is `BOOT_METHOD=ram-only`, so this project's tools refuse the
  tablet. Opening an install path needs the §3.1 entry first.

## Partitions

UFS with 4096-byte logical blocks: six LUNs and 76 partitions.

| LUN | Holds |
| --- | --- |
| `sda` | 31 partitions: `modemst1`, `modemst2`, `fsc`, `ssd`, `persist`, `efs`, `param`, `debug`, `sec_efs`, `misc`, `keystore`, `frp`, `rawdump`, `bota`, `persistent`, `steady`, `dsp`, `modem`, `boot` (`sda19`, 96 MiB), `recovery` (`sda20`, 96 MiB), `dtbo` (`sda21`, 24 MiB), `apnhlos`, `vbmeta_system`, `metadata`, `super` (`sda25`), `prism`, `optics`, `cache`, `omr`, `spu`, `userdata` (`sda31`, about 49 GiB) |
| `sdb`, `sdc` | `xbl`, `xbl_config` |
| `sdd` | `cdt`, `ddr`, `pad` |
| `sde` | 36 bootloader, TrustZone and support partitions, among them `abl`, `tz`, `hyp`, `vbmeta` and `devinfo` |
| `sdf` | `fsg`, `pad` |

The tablet uses its own storage guard, not the shared one in `initramfs/init`.
Its initramfs makes every block device read-only, checks that `userdata` has the
expected place, number, size and label, and only then opens `userdata` and its
disk. The kernel refuses writes to a partition on a read-only disk, so `sda`
itself is writable; its `/dev/sda` node is removed instead. The installed system
repeats the check every 5 seconds and restarts to recovery if it fails.

## Kernel

`7.3.3-gta4xlve`: stable v7.3.3, not linux-omamobile, which has `sm7125.dtsi`
but no board file for this tablet. On top of it:

1. The 25-patch series in
   [pliskin-industrie/gta4xlve-pmos](https://github.com/pliskin-industrie/gta4xlve-pmos/tree/ac40ad2236515ed363f589ae9ffce851e01a2290),
   which builds on mikroffarad's
   [`gta4xlve-dev`](https://github.com/mikroffarad/linux/tree/gta4xlve-dev)
   tree. The board device tree, panel, touch and audio base come from there.
   The credit for that work is theirs.
2. Fixes made for this port, in
   [sivanalluri1/omarchy-mobile](https://github.com/sivanalluri1/omarchy-mobile/tree/0f0e3e5804d55a78758b1ec01cc16254851c85c7/patches/mainline).
   None has been sent upstream.

| Fix | Why |
| --- | --- |
| Himax: 80-byte report for this board | Samsung's firmware adds 24 bytes, and the checksum covers all of them |
| Device tree: MDSS core reset; no panel reset GPIO or supplies | With the inherited nodes the controller sent only its ESD notification (`0xEC`) |
| `tas2562`: return the shutdown GPIO's probe deferral | The amplifiers bound without a reset line and every register access failed |
| `qrtr`: wait for our HELLO before announcing servers | The modem stalled in 2 of 4 starts before it and in none of 6 after |
| SM5714: 8-bit registers, no charge-control writes | The inherited driver used 16-bit accesses and phone current limits |
| Battery temperature from the board thermistor | The gauge's own value read about 10 °C too high |
| CAMSS: SC7180/SM7125 support | For the front camera, after George Chan's 2024 linux-media series |

The S Pen and front camera nodes are added at run time by out-of-tree modules.
That is a bring-up shortcut: the one kernel with the pen node in its device tree
gave a black screen and no USB, once, cause not established. They have to become
normal device-tree nodes before they are proposed for linux-omamobile.

## Known problems

- **Charging is not managed by Linux.** The driver only reads the charger's
  state; whatever the firmware set up stays in force, without a temperature or
  current policy of ours. Don't leave the tablet charging unattended under this
  kernel.
- **USB network stalls when idle.** After the computer suspends the link, it
  doesn't resume. The device package sends one small packet every 4 to 5 seconds
  while a computer is connected, which helps but isn't enough: the link has still
  dropped a few minutes after a restart, and only replugging the cable brought it
  back. The tablet kept answering over Wi-Fi.
- **Unexplained restarts:** the tablet restarted by itself three times during
  camera bring-up, once with a kernel fault. The causes aren't known. The final
  camera driver then passed 98 of 98 starts, each after a power cycle of the
  camera block, without a context fault.
- **S Pen:** one I2C read in 32 fails and is retried.
- **Sound:** 24-bit samples come out almost silent; the package sets 16-bit.

## 2026-12-24: bootloader fastboot

Read with `fastboot getvar` only; nothing was flashed, erased or booted.

| | Recovery (fastbootd) | Bootloader |
| --- | --- | --- |
| `is-userspace` | yes | no |
| `product` | `gta4xlveu` | empty |
| `version-bootloader` | `P613XXS8CYE1` | empty |
| `unlocked`, `secure` | yes, yes | yes, yes |
| Slots | `slot-count` 0 | slot variables don't exist |
| `max-download-size` | 256 MiB | 768 MiB |

The bootloader lists the partitions with the sizes given above: `boot` and
`recovery` 96 MiB, `dtbo` 24 MiB. A tool that checks `product` or
`version-bootloader` can't identify the tablet there. Not tested: `fastboot boot`,
`fastboot flash`, and a way in by the buttons.

## 2026-12-24: tools/phone-smoke

All required checks passed except the boot check, which is skipped because a
single-slot tablet has no slot to report. The camera was being tested at the same
time by another session, so the context faults in the report (SID `0x820`,
the camera's stream) are that test's, from before the final camera driver.

- Storage guard: 76 partitions, only `userdata` writable.
- Root: ext4 on `userdata`. No oops, BUG or WARN, no failed units.
- Session, display, render node, touch, buttons, Wi-Fi link, battery and sound
  card present. Bluetooth controller present, switched off.
- 524 error lines in `dmesg`, most of them the camera faults above.

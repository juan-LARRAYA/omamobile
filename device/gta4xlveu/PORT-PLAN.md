<!-- SPDX-License-Identifier: MIT -->
# Omamobile: Samsung Galaxy Tab S6 Lite (2022 Wi-Fi, `gta4xlveu`, `SM-P613`) port plan

- **Status (2026-12-24):** Omamobile's shell runs from `userdata` on the owner's
  tablet, on a kernel and boot image built outside this project. Nothing in this
  repository can write to the tablet yet. Evidence: [NOTES.md](NOTES.md).

## Safety (`CONTRIBUTING.md` §3.1, phones without A/B slots)

The descriptor stays on `BOOT_METHOD=ram-only` with empty `BOOT_IMAGES` and
`UFS_RW` until all of these are done:

1. An entry for `gta4xlveu` in CONTRIBUTING.md §3.1, agreed with the maintainer:
   the partitions an installer may write (`boot`; `dtbo` is an open question, as
   Samsung's ABL needs an overlay that fits the mainline device tree), the way
   into Download Mode by the buttons, and the forced restart.
2. The backup completed with the four partitions it lacks
   ([notes](NOTES.md#boot-chain-and-what-is-on-the-tablet-contributingmd-31)).
3. The stock firmware for the installed bootloader downloaded and checked again,
   and the way back to stock written down step by step and rehearsed.
4. The shared storage guard working on this tablet, in place of its own.
5. A decision between fastboot and Download Mode as the install route. The bootloader
   answers `fastboot getvar`; whether `fastboot boot` and `fastboot flash` work, and
   which buttons lead there, is untested ([record](NOTES.md#2026-12-24-bootloader-fastboot)).
6. A decision on what the initramfs does without a USB host. On a single-slot
   tablet a panic restarts into the same image. The tablet's current initramfs
   starts a RAM rescue system after three unfinished starts.

Never write `efs`, `sec_efs`, `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`,
`param`, `steady`, `persistent`, `devinfo`, `vbmeta*`, or anything on `sdb` to
`sdf`. Don't leave the tablet charging unattended under a mainline kernel
([why](NOTES.md#known-problems)).

**Buttons.** Forced restart: hold Power + Volume Down until the screen goes
black, then let go; confirmed under Android. Download Mode: with the tablet off,
hold Volume Up + Volume Down and connect a computer by USB, then press Volume Up
at the warning. The owner has entered Download Mode by hand, but the exact
sequence still has to be confirmed step by step for the §3.1 entry.

## Steps

| Stage | Goal | Status |
| --- | --- | --- |
| M0 | Descriptor, notes and plan in this repository | This change |
| M1 | First light: kernel, USB network, SSH, all storage read-only | Passed on the outside kernel |
| M2 | Root on `userdata`, everything else read-only | Passed with the tablet's own guard; not with the shared one |
| M3 | Display, GPU, touch, shell | Passed on the outside kernel |
| M4 | Wi-Fi, Bluetooth, speakers, microphone, S Pen, front camera | Passed on the outside kernel, with the gaps in the notes |
| M5 | Board device tree and fixes in linux-omamobile | Not started. The authors of the inherited patches must be credited and their sign-offs obtained |
| M6 | `omamobile-device-gta4xlveu` package | Exists outside this repository; to be proposed after M5 |
| M7 | §3.1 entry, shared guard, install path | Not started |
| M8 | Charging policy, suspend, headset jack, rear camera, sensors | Not started or in progress; none works yet |

M5 is one topic per pull request: the board device tree without the pen and
camera first, then the touch report, `tas2562`, `qrtr` and SM5714. Two other
SM7125 ports are under review here, the Galaxy A52 4G
([#1450](https://github.com/omamobile/omamobile/pull/1450)) and the Redmi Note 9
Pro ([#1590](https://github.com/omamobile/omamobile/pull/1590)); shared SoC work
should be agreed with them.

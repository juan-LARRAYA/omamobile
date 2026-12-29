<!-- SPDX-License-Identifier: MIT -->
# Xiaomi Pad 7 Pro (`muyu`) bring-up notes

Findings for the Xiaomi Pad 7 Pro port, newest first. It is a community port on one retail tablet:
model `24091RPADC`, the Chinese version, with 8 GB of RAM and 128 GB of UFS. What is stated below was
run or read on that tablet, and the date says when; an inference is marked [I]. Nothing here names
the tablet: no serial, MAC addresses or network names.

**Where the port stands:** the shared `initramfs/init` runs from memory with `fastboot boot`, with
every partition read-only. There is no Arch root yet, so no Omarchy session. `device.conf` is
`ram-only`: `bin/omamobile` and `tools/install-phone` refuse the tablet.

## Hardware

| Part | What it is |
| --- | --- |
| SoC | Qualcomm SM8635 (Snapdragon 8s Gen 3) |
| GPU | Adreno 735, chip ID `0x43030b00`, driven as an A740-generation part, as Qualcomm's driver does |
| Panel | 3200x2136, Novatek NT36532, two DSI links with DSC |
| Backlight | two Kinetic KTZ8866 |
| Touch | the NT36532's own, on SPI; the host loads its firmware |
| Wi-Fi, Bluetooth | WCN7850 |
| Audio | four Awinic AW88261 amplifiers, WCD9395 codec |
| Storage | UFS, 4096-byte sectors, six LUNs |

Two traps for other units:

- **Two panels.** The tablet ships with a Tianma panel (`o81_36_02_0a` in stock's device tree) or a CSOT
  one (`o81_42_02_0b`, this unit). In the stock dtbo of `OS2.0.206.0.VOYCNXM` the two nodes differ only
  in the panel's on-command, its ID and its name. The kernel below selects the CSOT command sequence.
  The touch firmware is per panel vendor as well.
- **Memory size.** The device tree is built into the kernel, so the bootloader doesn't correct it. On this
  8 GB unit stock's kernel log shows memory ending at `0x9ffffffff`. A device tree written for the
  12 GB model reaches `0xb00000000` and hands the kernel 4 GiB that doesn't exist.

## Kernel

Outside linux-omamobile: [`7z0423arsenova/linux`, branch `muyu-v7.4-rc3`](https://github.com/7z0423arsenova/linux/tree/muyu-v7.4-rc3)
at `4225b5d65ab9`, Linux 7.4-rc3 plus 41 commits:

- 36 from [yym108/xiaomi-pad-7-pro-mainline-linux](https://github.com/yym108/xiaomi-pad-7-pro-mainline-linux)
  at `b30c5dea04bf`: the SoC's clocks, pin controller and interconnect, the board's device tree, the panel,
  touch and audio drivers. That port made this one possible.
- 5 for this unit: the CSOT panel, 8 GiB of memory, USB host mode, the Adreno 735 as an A740-generation
  part, and the reboot reason. The memory and USB ones are patches 01 and 02 of
  [Sunshow/xiaomi-pad-7-pro-omarchy](https://github.com/Sunshow/xiaomi-pad-7-pro-omarchy).

Config: that port's `kernel/muyu_slim.config`, then [`kernel.config`](kernel.config). The image that ran
also had game controller and container options on, which this test doesn't use.

What keeps it out of linux-omamobile for now: the tree is based on 7.4-rc3 and linux-omamobile on
7.3-rc6, and the 36 commits carry no `Signed-off-by:` from their author.

## Boot chain

- **Fastboot by the buttons:** hold Volume Down and Power until `FASTBOOT` appears.
- **Fastboot from Linux:** a restart with the argument `bootloader` ends in fastboot. The reason goes through
  the PMIC's SDAM (`0x7148`, bits 1-7), at the address stock's device tree gives.
- **`fastboot boot` takes a header-v4 image** on the unlocked bootloader. The image has a kernel and no
  ramdisk: the `Image` with the DTB appended, OS version 14.0.0 and patch level 2025-08, as in stock's
  `boot`.
- **Everything is inside the `Image`.** The initramfs is built in (`CONFIG_INITRAMFS_FORCE` ignores the
  bootloader's), the command line is forced, and `setup_machine_fdt()` reads a device tree linked into the
  kernel instead of the bootloader's. So stock's `dtbo` and `vendor_boot` stay as they are.
- **A plain image on `boot_b` doesn't start.** Stock's `vbmeta` has a chain descriptor for `boot` (and for
  `recovery` and `vbmeta_system`). On 2026-12-25 an image without an AVB footer was flashed to `boot_b` and
  slot B set active: the bootloader started stock from slot A instead, and slot B then read
  `slot-unbootable: yes`. A slot-B install would need `boot` with an AVB footer, as the
  Pixels' `AVB_FOOTERS` do [I].

## Slots and what is on them (CONTRIBUTING.md §3.1)

The owner had installed a Linux system of their own on this tablet before the test below, by hand and
outside Omamobile's tools. Some of those writes are ones this project forbids. **The memory-only test needs
none of them**; they are listed because the tablet is not in its factory state.

| Where | What is there now | How it got there |
| --- | --- | --- |
| slot A | stock `OS2.0.206.0.VOYCNXM`; it still started after the partition change below | never written by hand |
| `boot_b` | the kernel above with the owner's own initramfs | `fastboot flash boot_b`, twice on 2026-12-25 |
| `vbmeta_b` | stock's `vbmeta`, with verification turned off | `fastboot --disable-verity --disable-verification flash vbmeta_b`, 2026-12-25 |
| `userdata` | cut from about 106 GiB to 30 GiB, its first 4 MiB zeroed | LUN `sda`'s GPT rewritten, primary and backup, 2026-12-25 |
| `linux` (`sda33`) | the owner's Linux root; this partition is not in stock's table | the same GPT rewrite, then `fastboot flash linux` |
| LUN `sde`'s GPT | slot B active, and `boot_b`'s successful flag (attribute bit 54) set in the primary and the backup | `fastboot set_active b`, twice; the flag written from the owner's system, 2026-12-25 |
| bootloader firmware, `modem`, `persist`, `modemst1`, `modemst2`, `fsg`, `fsc` | stock | never written by hand |

Before the first write, every LUN was copied read-only off the tablet, without `super` and `userdata`, with
SHA-256 sums. The copy is kept off GitHub.

**LUNs:** `sda` holds `super`, `userdata`, `misc` and `devinfo`; `sdb` and `sdc` the two slots' `xbl`; `sdd` `cdt` and
`ddr`; `sde` both slots' `boot`, `init_boot`, `vendor_boot`, `dtbo`, `vbmeta`, `modem` and bootloader firmware; `sdf`
`modemst1`, `modemst2`, `fsg`, `fsc` and `persist`. With `boot_b` on `sde`, a slot-B install needs
`UFS_RW_LUNS="sde"`.

## 2026-12-25: memory-only first light

`fastboot boot` of one image, then a restart back into the installed system. Nothing was flashed.

| Item | Value |
| --- | --- |
| Boot image | header v4, SHA-256 `d5b70f6e1c5e89cb83d832d2a750ecf55809893706a3b66b23e1140a50d661d2` |
| Kernel | `7.4.0-rc3-muyu+`, the source tree of `4225b5d65ab9` |
| Initramfs | staged by `bin/omamobile initramfs` at `0abae365`; its `init` is byte-identical to `initramfs/init` |
| Command line | `console=tty0 fbcon=font:TER16x32 loglevel=4 clk_ignore_unused pd_ignore_unused initramfs_async=0 panic=10 omamobile.initramfs omamobile.ufs-probe` |

`bin/omamobile initramfs` refuses `ram-only` devices, so it ran from a build-only descriptor that isn't in this
repository. The allowlist it packs (`etc/omamobile-ufs-rw` and `etc/omamobile-ufs-rw-slot`) was then removed, which the init
treats as "every partition read-only", and the archive was built into the kernel.

- **Boot:** the init starts at 1.06 s of kernel time and prints `ready` at 1.39 s. SSH to `root@172.16.42.1` works; the
  first command of the report ran at 6.66 s.
- **Storage guard:** six LUNs with 122 partitions, all read-only. `/dev/sda`'s whole-disk node is gone, `sdb` to
  `sdf` are read-only as disks, and nothing from the UFS is mounted. The first 24 KiB of `sda` and `sde`, which hold their
  partition tables, have the same SHA-256 before and after the test.
- **UFS is SCSI host 0:** `sda` to `sdf` are `0:0:0:0` to `0:0:0:5`, in order on this boot.
- **Display:** the console runs on the msm DRM framebuffer at 3200x2136. The init's messages were read back
  from `/dev/fb0`.
- **USB:** the gadget on `a600000.usb` configures at high speed as NCM and ACM, with the role switch in `device`. The ACM console
  wasn't opened.
- **Input:** power, volume and the touchscreen register as input devices. No key was pressed, and touch has no firmware
  in this image.
- **Kernel log:** no oops, `BUG` or `WARNING`. The image carries no firmware, so the ADSP, the CDSP, the GPU, Bluetooth,
  Wi-Fi, touch and the keyboard controller report missing files, and Wi-Fi's probe fails. Ten SMMU faults from the display's stream (`0x1c00`) appear between
  0.11 s and 0.14 s and then stop: the display is still reading the bootloader's picture while the kernel takes the SMMU
  over [I].

## 2026-12-25: the same kernel under other roots

These ran on the same tablet with kernels from the same branch, but not from an Omamobile image: a memory-only test
root, and the owner's installed system, both with the firmware files installed. They show what the kernel can do, not what
Omamobile does yet.

- **Display:** 120 Hz. `kmscube` on the panel runs at 120.0 fps.
- **GPU:** Adreno 735 with Mesa 26.3.2, Turnip and freedreno. vkmark 2025.01 completes off-screen, at up to 1000 MHz.
- **Touch:** positions are right in all four corners. With several fingers down, contacts jump: 217 jumps of more than
  400 px in 5,790 samples of one recording, and none in 949 samples with one finger. It looks like the driver swaps
  tracking IDs [I].
- **Wi-Fi:** `ath12k` associates on 5 GHz at 80 MHz with two streams. The interface's address starts with
  `00:03:7f` and was different on each of two boots, so a saved network bound to the address doesn't reconnect.
- **Bluetooth:** the controller loads its firmware. It wasn't powered on or paired.
- **Battery:** `qcom_battmgr` reports capacity, voltage and temperature.
- **Audio:** the sound card registers with playback and capture devices. Nobody has listened to it yet.

## Not tested, and next steps

- **Not tested:** an Arch root and the Omarchy session, the buttons, pairing, sound by ear, sensors, cameras, suspend,
  the charging rate, the fingerprint sensor, any other unit, the Tianma panel, the 12 GB model.
- **Next:** an NFS root (`OMAMOBILE_NFSROOT`), which still writes nothing to the tablet. The kernel needs `CONFIG_NFS_FS` for it.
- **Before any slot-B install:** a §3.1 entry for the tablet, `boot` with an AVB footer, and the slot flag in the GPT.

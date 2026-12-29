<!-- SPDX-License-Identifier: MIT -->
# OnePlus 6 (enchilada) bring-up notes

Findings from one retail OnePlus 6 (`ONEPLUS A6000`, `oneplus,enchilada`,
Qualcomm SDM845 / Snapdragon 845), newest first, and from a second one in
the entries whose headings say "second phone". Claim and discussion:
[#432](https://github.com/omamobile/omamobile/issues/432). Captures
(`fastboot getvar all`, the partition map, command lines) stay off the
repository; facts from them are quoted here. Dates and times are US Eastern
(UTC−5).

Every entry says how the phone was booted (`fastboot boot` into RAM, or
the image on `boot_b`) and where its root was (the shared initramfs, or
the Arch root on `userdata`). Two builds of one kernel were used, both
Linux `7.1.0-rc1-sdm845` from the
[sdm845-mainline tree at tag `sdm845-7.1-rc1-r0`][sdm845-tag]
(`85f1df2a4ec7`) with the qcom-sdm845 kernel configuration that tree is
distributed with, and the upstream `qcom/sdm845-oneplus-enchilada.dtb`:

- **the first-light kernel**: exactly that;
- **the netfilter kernel**: the same, plus the six netfilter matches in
  the 2026-11-05 firewall entry.

linux-omamobile, which carries the same upstream DTS, has not been
tried yet; it is next.

[sdm845-tag]: https://gitlab.com/sdm845-mainline/linux/-/tree/sdm845-7.1-rc1-r0

## Slots and what is on them (CONTRIBUTING.md §3.1)

**Slot A does not hold stock Android.** This is a §3.1 event, recorded
here as the maintainer asked on #432. Putting stock back on slot A is
outside the project ([the maintainer's decision on #432](https://github.com/omamobile/omamobile/issues/432#issuecomment-6708103355)):
this tree only writes slot B and `userdata`, and never `vbmeta`. If it is done, it is the owner's own step, with
OnePlus's own images, and it is recorded on #432 (slot flags before
and after, what was flashed and from which image, then a fresh
read-only radio backup). The owner has decided not to restore it, so
slot A keeps the rescue. This port stays RAM-only (`fastboot boot`)
until the slot-B install and its CONTRIBUTING.md §3.1 entry are agreed.

| Where | What is there now | How it got there | Storage guard? |
| --- | --- | --- | --- |
| `boot_a`, `system_a` | a small Arch Linux ARM rescue root and its kernel | `fastboot flash boot_a` and `fastboot flash system_a`, 2026-11-04, after a third-party Android build had replaced stock OxygenOS | its own, not the shared init: see below |
| `boot_b` | a header-v0 boot image of this port, netfilter kernel; its command line has no `omamobile.initramfs`, so the shared init hands off to the Arch root on `userdata` | `fastboot flash boot_b`, 2026-11-04 (first-light kernel); again 2026-11-05 16:15 (netfilter kernel) | yes: the shared `initramfs/init`, which leaves `boot_b` read-only (LUN `sde`, see first light) |
| `dtbo_b` | erased | `fastboot erase dtbo_b`, 2026-11-04: the third-party build's downstream overlays would not apply to a mainline DTB | - |
| `vendor_a`, `vendor_b`, `odm_a`, `odm_b`, `system_b` | leftovers of the third-party Android build | that build's installer | - |
| `userdata` | an Arch root built by `bin/omamobile`, with packages added from the rescue (below) | `fastboot flash userdata`, 2026-11-04 | - |
| bootloader firmware (`xbl`, `abl`, `tz`, `modem`, ...) | OxygenOS firmware, identical on `_a` and `_b` | never written by this port | - |

**Writes made by hand.** Every write below was typed by hand, outside
`tools/install-phone` and `bin/omamobile` (whose installer path refuses
`android-v0`), and none will be repeated:

- `fastboot`: `flash boot_a` and `flash system_a` (the rescue),
  `erase dtbo_b`, `flash userdata`, `flash boot_b` twice, and
  `--set-active`, which writes the GPT slot flags, to move between A and B.
- From the rescue, into `userdata`: on the night of 2026-11-04 the
  image's first 24 KiB were rewritten and the partition's last 1 MiB
  zeroed, because a nested GPT left from the third-party build kept
  overwriting the flashed image's head; on 2026-11-05 linux-firmware
  (`whence`, `atheros`, `qcom`), the device package and a kernel module
  tree were installed into the Arch root, and ufw enabled there. On
  `system_a`, the rescue's own root, `systemd-pstore` was enabled.

All of it happened before the maintainer's reply on #432 except the last
three steps of 2026-11-05: that reply was posted at 16:13 (21:13 UTC),
and `flash boot_b` (netfilter kernel), `--set-active=a` and the package
install into `userdata` ran from 16:15 to about 16:20, before I had read
it. Since then the only commands sent to the phone have been the read-only
backup, one `fastboot boot` (2026-11-05 16:35), `getvar` and one rescue
boot to read the slot flags again (below). No
slot flag is written again until this phone has a per-device entry in
CONTRIBUTING.md.

**Slot flags** (read-only; `fastboot getvar all`, except the last row):

| Read | `current-slot` | A: successful / unbootable / retry-count | B: successful / unbootable / retry-count |
| --- | --- | --- | --- |
| 2026-11-04, before any write of this port | a | no / no / 6 | yes / no / 7 |
| 2026-11-07 | a | no / no / 5 | no / no / 7 |
| 2026-11-07, after one more rescue boot, read in the rescue from `sde`'s GPT attributes (`sfdisk --dump`) | a | no / no / 5 | no / no / 7 |

Between the two reads, B lost its successful mark (left by the third-party
build; `--set-active=b` clears it and nothing of this port marks a slot)
and A's retry count went from 6 to 5. Neither slot is marked unbootable.

Slot A is not marked successful, but a rescue boot does not spend one of
its tries here: after one more rescue boot A was still at 5 and B at 7
([#432](https://github.com/omamobile/omamobile/issues/432#issuecomment-6716747930)). What took A from 6 to 5 between the first two reads is not
known. Neither slot is near 0.

**The slot-A rescue.** It is not the shared init and has no initramfs (an
empty ramdisk): the kernel mounts `system_a` from the `root=` that ABL
appends, and `system_a` is mounted read-write. Its own udev rule
(`60-rescue-ufs-guard`) sets `ro=1` on every UFS partition except four
allowed writable ones, `system_a`, `userdata`, `boot_b` and `dtbo_b`, and
makes read-only every disk holding none of them; it keeps the whole-disk
nodes. That protects against accidents only. It replaces nothing in this
tree and goes away if stock is restored.

**With no USB host**, a `fastboot boot` of the shared init gives up after
20 s and panics, and `panic=10` reboots the phone. ABL then starts the
active slot, A, which is the rescue.

## 2026-12-12, second phone: plymouth stalls on a USB serial console the host never configured

Eight boots on 2026-12-11 and 12 used a debug command line with
`console=ttyGS0 console=tty0`, the kernel console also on the gadget's
ACM port. In 4 of them the laptop could not read the gadget's
configuration descriptor (`can't read configurations, error -110`, 5 s
after the gadget appeared), and each of those 4 went wrong in plymouth.
Where the laptop's next enumeration worked, `plymouth-start` took 2.75 and
2.76 s and ended within half a second of that enumeration. Where the port
never came back (`-71` from then on, also after replugging),
`plymouth-start` never finished: nothing after `sysinit.target` started,
the screen stayed black or stopped on the last status line, the journal
ends 16 to 17 s in, and no start timeout was logged. The 08:52 boot below
was one of these. The 4 boots whose enumeration went through started
plymouth in about 0.2 s.

With `plymouth.ignore-serial-consoles` added to the same command line, 3
of 6 boots met the same `-110`: two enumerated again, and in one the port
never came back, also after replugging. All six reached
`graphical.target`, and plymouth started in 0.19 to 0.23 s in the five
whose journal kept it; the one with the dead port got there at 7.8 s and
ran until it was restarted by hand. So with `ttyGS0` among its consoles,
plymouth stalls while the host has not configured the gadget, and for good
when the host never does; which call it waits in was not found. The
descriptor's `CMDLINE` has no `ttyGS0`. A debug command line that adds it
should add `plymouth.ignore-serial-consoles` as well. The USB failure
itself is in this phone's link (cable, connector or port): the dead port
stayed dead while the system ran normally.

## 2026-12-12, second phone: a GPU fault, then a reset into crash-dump mode

Once in those 14 boots, 17.3 s in, as Hyprland started: `adreno
5000000.gpu: [drm:a6xx_irq] *ERROR* gpu fault ring 0 fence ffffff0b status
00DF05A5`, then `hangcheck recover!` with Hyprland as the offending task,
and Hyprland crashed. About 6 s later the phone reset into Qualcomm's
crash-dump mode (`05c6:900e`). Its RAM was read through that mode by a
short script on the laptop that speaks the Sahara protocol's
memory-debug mode (as in the kernel's `drivers/accel/qaic/sahara.c`): it
only answers the phone's hello and asks for memory reads, and sends no
reset and no write. The RAM held at least 11 kernel records after the
last one the consoles printed (17.41 s), among them an arm64 register
dump, but their text had not left the CPU caches, so the header and the
call trace are lost; ramoops' oops records were empty. The copy held
everything that was in RAM, the Wi-Fi password among it, so it stayed
private and was deleted after the reading. The 05:49 reset below also
came about 17 s in, but it went to slot A, not to that mode.

## 2026-12-11, second phone: its slots and the writes made by hand

A second retail `ONEPLUS A6000` (OxygenOS 9 firmware; bootloader unlocked
before this port). Its slot A does not hold stock Android either, a §3.1
event. Every write was made by hand (the owner at fastboot, the rest over
SSH with the owner's go); none went through `tools/install-phone` or
`bin/omamobile`:

- 2026-12-07, before this port, another system's install on the active
  slot A: `fastboot erase dtbo`, `fastboot flash boot`, `fastboot flash
  userdata`.
- 2026-12-11 05:41, this port: `fastboot flash userdata` (a sparse root
  image, without an erase first: see the `userdata` entry below), then
  only `fastboot boot`. From the RAM initramfs: that entry's repair, and
  package installs into the Arch root.

No `--set-active`, and nothing written to slot B, `vbmeta`, the bootloader
or the radio partitions. The slot flags, read with `fastboot getvar` on
2026-12-12: current slot A; A successful, not unbootable, retry count 6;
B not successful, not unbootable, retry count 0.

## 2026-12-11, second phone: Wi-Fi through a read-only rmtfs, and the modem is never stopped

**Boots.** Every boot was a `fastboot boot` into RAM of a header-v0 image,
slot A active, root the Arch root on `userdata`. Kernel
`7.1.0-rc1-sdm845-omamobile`: the tag and qcom-sdm845 configuration
(revision `r6`) above, with the two patches packaged with it (a libbpf
use-after-free fix, dynamic ftrace), plus the six netfilter matches of the
2026-11-05 entry, Landlock and a built-in NFS client; built with clang.
Mesa: Arch Linux ARM's, with freedreno, as in the 2026-12-09 entry below.
The firmware the remote processors load (`qcom/sdm845/OnePlus/enchilada/`:
`mba.mbn`, `modem.mbn`, `wlanmdsp.mbn` and the DSPs') was not read from
this phone's partitions, and none of it is committed; since
[#1374](https://github.com/omamobile/omamobile/pull/1374) the owner's
laptop reads it from the phone itself ([FIRMWARE.md](FIRMWARE.md)). With
these files the ADSP, CDSP and SLPI also come up by themselves, about
6 s in; audio and sensors were not tried. A read-only `tools/nv-backup`
ran first (07:52), with the descriptor's `NV_PARTS`.

**What runs.** The shared Qualcomm packages, unchanged: `qrtr` 1.2,
`rmtfs` 1.3 and `tqftpserv` 1.3, with the kernel's QRTR name service and
`qcom_pd_mapper` (no pd-mapper in userspace).

- rmtfs runs as shipped, `rmtfs -r -v -P -o /var/lib/rmtfs`: every
  partition is opened read-only and the modem's writes stay in RAM. The
  links under `/var/lib/rmtfs` are made at each boot by `PARTNAME`,
  refused unless each name is found once and reads `ro=1`: `modemst1`,
  `modemst2`, `fsg`, `fsc` (LUN `sdf`) and OnePlus's `oem_stanvbk` and
  `oem_dycnvbk`, which rmtfs 1.3's table serves as `/oem/nvbk/static`
  and `/oem/nvbk/dynamic`. The modem opened all six. It also asked for
  `/boot/modem_fsg_oem_1` and `_2`, which that table doesn't have
  (rejected, nothing failed), and tqftpserv answered
  `/readwrite/ota_firewall/ruleset` with not found.
- The MPSS is the remoteproc whose device is the `qcom,sdm845-mss-pil`
  (its `remoteprocN` number changed between boots: 0, 1 and 3 were
  seen). With rmtfs and tqftpserv published on QRTR (services 14 and
  4096), `start` written to its `state` booted `mba.mbn` ("MBA booted
  without debug policy, loading mpss"), and the modem was up about 2.5 s
  later.
- `ath10k_snoc` then found the WCN3990 (hw1.0, QMI chip_id `0x30214`,
  board_id `0xff`, firmware API 5; board data from linux-firmware's
  `ath10k/WCN3990/hw1.0/board-2.bin`). No MAC address reaches the driver
  ("invalid MAC address; choosing random"). A scan saw 2.4 and 5 GHz
  networks, NetworkManager joined the owner's network 8 to 11 s after
  the modem was up, and the phone's traffic went over it.
- The WCN3990's DMA is behind the SMMU. The device tree puts it there
  (`iommus = <&apps_smmu 0x0040 0x1>`, from `sdm845.dtsi`), and as it
  probed, this kernel logged `platform 18800000.wifi: Adding to iommu
  group 9`. `readlink` of its `iommu_group` wasn't run on these boots;
  on 2026-12-19, on the 7.3.7 kernel of FIRMWARE.md's runs,
  `readlink /sys/bus/platform/devices/18800000.wifi/iommu_group`
  printed `../../../../kernel/iommu_groups/9`, a group of its own whose
  `type` reads `DMA`, and `arm_smmu`'s `disable_bypass` read `Y`. On
  both kernels the command line, ours with what the bootloader appends,
  has no IOMMU or SMMU parameter (no `iommu.passthrough`, no
  `arm-smmu.disable_bypass`), and the configuration keeps the defaults
  that translate: `CONFIG_IOMMU_DEFAULT_DMA_STRICT=y` and
  `CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y`.
- Started at boot (ordered after `multi-user.target`), the modem was up
  at 9.6 and 10.5 s and Wi-Fi associated at 17.8 and 18.6 s, in the two
  boots that did so.
- The 10:37 boot then ran 14 h 43 min with the MPSS up: Wi-Fi stayed
  associated throughout (one NetworkManager activation, no disconnect),
  ath10k reported no firmware crash, and no unit failed. After each of
  two USB disconnects in it, NCM, ACM and SSH came back within 2 s,
  without a reboot.

**Never stop the MPSS.** The first try (08:08) used `rmtfs -s`, which
starts the MPSS once rmtfs serves and stops it when rmtfs exits. At the
next reboot (08:35, `systemctl reboot --reboot-argument=bootloader`),
stopping it logged `qcom-q6v5-mss 4080000.remoteproc: port failed halt`,
and the phone came up in Qualcomm's crash-dump mode ("CrashDump Mode" on
the screen, USB `05c6:900e`) instead of fastboot; holding the buttons left
it. The same message appeared in an earlier shutdown of this phone under
another root with the same kernel version. Since then nothing stops the
MPSS: it is started through sysfs as above, its remoteproc `recovery` is
set to `disabled` first (recovering from a crash takes the same stop
path), at shutdown rmtfs and tqftpserv just exit, and the reboot resets
the modem with the SoC (`qcom-q6v5-mss` has no shutdown hook). Eight
reboots with the MPSS running reached fastboot, 10:01 and 10:25 that day
and six on 2026-12-12 (one after 15 h 45 min up), each with "Rebooting
with argument 'bootloader'" and no "port failed halt".

## 2026-12-11, second phone: the PMIC RTC sets the clock back to 1971

Same boots. `rtc-pm8xxx` is a module in this configuration, and
`RTC_HCTOSYS=y` names `rtc0`, so when the module registers, about 5.7 s
in, the kernel sets the system clock from the RTC, undoing the time
systemd and timesyncd had restored moments earlier. The RTC reads
1971-02-15: it counts from an unset start, and Linux can't set it (its DT
node has no `allow-set-time`, so `RTC_SYSTOHC=y`'s updates don't change
it either). Until NTP answers, 8 to 30 s in when there is a network, the
clock reads 1971: TLS fails, and a daemon here (mihomo) panicked in its
init. What worked: once timesyncd has synchronized, save wall time minus
`/sys/class/rtc/rtc0/since_epoch`; when `rtc0` appears, wait for its
`hctosys` to read 1 and move the clock to the RTC plus that offset,
forward only. At 10:37 that set the clock at 6.45 s, within the RTC's
one-second resolution of NTP's answer 24 s later; the offset did not
change over 20 minutes, and 14 h 43 min into that boot the RTC plus the
offset was still within 2.5 s of NTP time.

## 2026-12-11, second phone: a sparse `userdata` flash keeps an earlier install's data

`userdata` had held another system's root, which keeps a partition table
of its own inside the partition. The root of this port went on as a
sparse image without `fastboot erase userdata` first, and a sparse flash
leaves the blocks it doesn't cover as they were, so that inner table's
backup copy stayed at the end. Later a primary table was written from
it over the start of the ext4 file system, group descriptors included
(the writer was not identified), and the root no longer mounted. Repaired
from the RAM initramfs (`omamobile.initramfs`), the overwritten blocks
saved first: the stray table's sectors zeroed, then `e2fsck -fy -b 32768
-B 4096` with an undo file; clean since, over five boots. An earlier
install's data can therefore survive under a new root written as a
sparse image; `tools/install-phone`'s `userdata` write has the same
property.

## 2026-12-11, second phone: two failed boots

- 05:49, the first boot of the fresh root reset about 17 s in. The journal
  on disk ends at 7.4 s, and pstore was empty. Not explained.
- 08:52, one boot hung before `sysinit.target`: `plymouth-start` never
  reached started and `plymouth-read-write` never finished, so nothing of
  basic or multi-user started and the screen stayed black. Its journal
  ends 16 s in with no kernel error. Explained in the first 2026-12-12
  entry above: plymouth on the USB serial console.

## 2026-12-09: Adreno 630 renders with freedreno

Booted with `fastboot boot` (netfilter kernel), root on `userdata`.
Nothing on the phone's other partitions was written.

- **The zap shader** is this phone's own `a630_zap.mbn`, built from the
  `/firmware/a630_zap.*` files in the stock OxygenOS 11.1.2.2 `vendor`
  image and placed at `qcom/sdm845/OnePlus/enchilada/a630_zap.mbn` under
  `/usr/lib/firmware`. It is signed for this phone and is not committed.
  With it the GPU probes and the 2026-11-05 `-2` is gone.
- **Mesa**: the project's `mesa 1:26.2.4-1.4` is built without
  freedreno, so it has no driver for this GPU. ALARM's
  `extra/mesa 1:26.3.1-3` and `vulkan-freedreno` replace it (the same
  swap as [r8q](../r8q/NOTES.md)); `IgnorePkg = mesa` keeps a project
  build from putting it back. [#1140](https://github.com/omamobile/omamobile/pull/1140)
  and [#500](https://github.com/omamobile/omamobile/pull/500) would add freedreno to the
  project's package.
- `eglinfo` reports `FD630`, OpenGL ES 3.2. The normal Omarchy session
  on Hyprland 0.57.0 runs at 1080x2280, scale 3, with the lock screen
  and on-screen keyboard drawn by the GPU; it stayed up for 40 minutes
  with no msm or GPU-fault messages.
- **Touch** (Synaptics S3706B) works by hand in that session: unlocking
  with the PIN pad, swipes, opening the menus and launching apps.
- **One unexplained crash**: the first session after bring-up aborted
  on Hyprland's graphics-reset check (`glGetGraphicsResetStatus`), with
  no GPU hang in the kernel log, and the watchdog restarted it in safe
  mode. A restart of the session did not reproduce it.
- **Still missing**: the remote processors (audio DSP, compute DSP,
  sensor hub, modem) stay offline. Their firmware is signed for this
  phone in the same way and lives under the same
  `qcom/sdm845/OnePlus/enchilada/` path, so Wi-Fi, audio, sensors and
  the modem wait on the same kind of install-time copy.

## 2026-11-11: `sde`'s GPT, and what marking `boot_b` would reach

Groundwork for this phone's [CONTRIBUTING](../../CONTRIBUTING.md) §3.1
entry, which the maintainer writes. `tools/mark-slot-b` exists, but the
descriptor sets neither `UFS_RW_LUNS` nor `SLOT_B_MARK` yet, so it refuses
this phone. Nothing here has written to the phone.

**`sde`'s GPT**, read on 2026-11-09 from the slot-A rescue (`sfdisk --dump`
and the raw sectors of both copies, read-only):

- 4096-byte sectors, 786432 of them (last LBA 786431); 96 entries of 128
  bytes. The primary header is at LBA 1 with entries in LBA 2-4; the backup
  entries are in LBA 786427-786429, with its header at 786431.
- `boot_b` is `sde39`, entry 38, at byte 768 of LBA 3 and of LBA 786428. So
  setting its bit 54 changes LBA 1, 3, 786428 and 786431, not the
  first entry sector.
- Before any install its attributes read `0x003a000000000000`: priority 2,
  not active, 7 tries, not successful, not unbootable. The CRCs then were
  entries `0x0a9fe94a`, primary header `0xb62ccea8`, backup header
  `0x619c2dc8`. `set-active b` rewrites all three, so the tool checks the
  live values, not these.

**What `sde` holds** (`PARTNAME`, 72 partitions), so what a whole-disk node
for it reaches:

- for each slot, `_a` and `_b`: `aop`, `tz`, `hyp`, `modem`, `bluetooth`,
  `mdtpsecapp`, `mdtp`, `abl`, `dsp`, `keymaster`, `boot`, `cmnlib`,
  `cmnlib64`, `devcfg`, `qupfw`, `vendor`, `vbmeta`, `dtbo`, `storsec`,
  `LOGO`, `fw_4j1ed`, `fw_4u1ea`, `fw_ufs3` to `fw_ufs8`;
- unslotted: `minidump`, `aging`, `op1`, `sec`, `devinfo`, `dip`, `apdp`,
  `msadp`, `spunvm`, `splash`, `limits`, `toolsfv`, `logfs`, `sti`,
  `logdump`, `ImageFv`.

`xbl` and `xbl_config` are not on `sde`. Which LUN holds them has not been
read yet.

**If both GPT copies on `sde` became invalid**, the phone could not load
`abl` from either slot, because `abl_a` and `abl_b` are on `sde`. Then there
is no fastboot, no `fastboot boot` and no slot-A rescue. The buttons would
not help either. The only way in would be Qualcomm's emergency download mode
(EDL, USB `05c6:9008`), with a programmer that matches this phone, to write
back the two read-only copies. A copy of `sde`'s LBA 0-5 and 786426-786431
(both GPT copies whole) and its `sfdisk --dump` were taken read-only on
2026-11-09, and their SHA-256 matched the phone's. They are kept off the
repository because they hold the disk's GUIDs. `tools/mark-slot-b` writes
one pair and reads it back before it touches the other, and a pair with one
sector old and one new goes first, so from a table with a valid copy at least
one copy stays valid after every single write. It saves the four old sectors on the
laptop first (`~/android/reference/enchilada/mark-slot-b-sde/`), so after a
cut cable the next run sees the half-written table and offers to finish the
write or put the old sectors back. The owner's acceptance on #432 has to
cover the EDL case in so many words before anything writes this table.

**The bit layout** is Qualcomm's ABL (`QcomModulePkg/Include/Library/PartitionTableUpdate.h`
in the `abl/tianocore/edk2` tree): `PART_ATT_PRIORITY_BIT` 48 (two bits),
`PART_ATT_ACTIVE_BIT` 50, `PART_ATT_MAX_RETRY_CNT_BIT` 51 (three bits),
`PART_ATT_SUCCESS_BIT` 54, `PART_ATT_UNBOOTABLE_BIT` 55. This phone's `abl`
is OnePlus's build of it, and bits 54 and 55 have never been seen set
here. Only `fastboot getvar slot-successful:b` reading `yes` after a write
would prove that bit 54 means "successful" to this bootloader.

## 2026-11-08: the LUN-aware guard, booted RAM-only

`fastboot boot` of an initramfs built from commit 2331a85 (the
`UFS_RW_LUNS` pull request, with `UFS_RW_LUNS=sde` in this descriptor),
the first-light kernel (`7.1.0-rc1-sdm845`); nothing written. From the
init's log and `/sys/block`:

- allowlist `boot_b userdata`; LUNs with allowlisted partitions `sda sde`;
- `/dev/sda` and `/dev/sde` removed;
- only `sda17` (`userdata`) and `sde39` (`boot_b`) writable; the other
  71 `sde` partitions `ro=1`;
- `sdb`, `sdc`, `sdd` and `sdf` read-only at the disk level;
- no UFS errors in the kernel log.

## 2026-11-05: complete backup

Taken from the slot-A rescue (`boot_a`, `system_a`), read-only. Every
partition by GPT label except `userdata` (this phone has no `super`),
both slots: 100 images, with `persist`, `modemst1`, `modemst2` and `fsg`
never mounted. The sha256 of each raw partition was taken on the phone
before the copy and checked again after transfer and after decompression;
99/100 match all three ways. The exception is `system_a`, which was the
running rescue root, so that copy is live; the image it was flashed from
is kept beside it. The backup is kept off the repository.

Every firmware partition is byte-identical between `_a` and `_b` (`xbl`,
`xbl_config`, `abl`, `aop`, `tz`, `hyp`, `devcfg`, `keymaster`,
`cmnlib`, `cmnlib64`, `qupfw`, `storsec`, `modem`, `dsp`, `bluetooth`,
`LOGO`), so the two slots' bootloader versions match.

## 2026-11-05: the firewall needs six netfilter matches

**Failure, booted from `boot_b`** (`--set-active=b`, first-light kernel,
root on `userdata`; 2026-11-04 and again 2026-11-05 15:41): the
first-light kernel configuration leaves out the xtables matches that
ufw's rules load through `nft_compat`. Without them `ufw-init` stops at
`before6.rules` (`-m rt`, `-m hl`) and `before.rules` (`-m limit`),
firstboot's "services and firewall" step never completes, and the
half-loaded ruleset blocks new SSH connections on `usb0`.

**Fix, booted with `fastboot boot`** (2026-11-05 16:35, the netfilter
kernel's `boot_b` image sent to RAM, slot A still active, root on
`userdata`; no `--set-active`): with the matches built as modules
(`NETFILTER_XT_MATCH_LIMIT`, `_HL`, `_STATE`, `_OWNER`, `_RECENT` and
`IP6_NF_MATCH_RT`), firstboot completed, `ufw status` was active with
`22/tcp on usb0 ALLOW IN` (IPv4 and IPv6), and fresh SSH sessions
worked. `kernel/configs/omamobile.config` already enables the same
matches, so linux-omamobile should not need this.

On the very first boot only, SSH on `usb0` was blocked for about 100 s:
`ufw.service` starts default-deny about 5 s into boot, and the `usb0`
rule arrives only when firstboot reaches its firewall step. Later boots
load the saved rule at once.

## 2026-11-05: Adreno 630 needs this phone's zap shader

Same boot as the firewall fix (`fastboot boot`, netfilter kernel, root on
`userdata`). With `linux-firmware-qcom`, `qcom/a630_sqe.fw` and
`qcom/a630_gmu.bin` load. The zap shader the DTB names,
`qcom/sdm845/OnePlus/enchilada/a630_zap.mbn`, is signed for this phone
and is not in linux-firmware, so `adreno_load_gpu` fails with `-2` and
the compositor cannot start. Like the modem's firmware, it has to come
from the phone's own partitions at install time and is never committed;
the modem/rmtfs plan will say how, before any radio step. Resolved on
2026-12-09 (entry above).

## 2026-11-04: RAM-only first light

A header-v0 boot image (first-light kernel, gzip `Image` with the DTB
appended, the shared `initramfs/init` with `omamobile.initramfs`), booted
with `fastboot boot`. It stayed in the initramfs, mounted nothing, and
wrote nothing.

- The USB gadget came up about 4 s after `fastboot boot`, and
  `ssh root@172.16.42.1` worked.
- The storage guard held: allowlist `boot_b userdata`, every `sd*`
  partition `ro=1` except `userdata` (`sda17`), `/dev/sda` removed,
  nothing mounted.
- **`boot_b` is on LUN `sde`, not `sda`.** The shared guard's `UFS_RW`
  only looks at `sda`, so `boot_b` and `dtbo_b` stay read-only (seen
  live). This is the same split as dodge. The guard can now open a second
  LUN (`UFS_RW_LUNS`, #530); enchilada's `UFS_RW_LUNS=sde` comes with the
  slot-B install, which gives `boot_b` on `sde` a writer.
- msm DRM came up (`fb0` is `msmdrmfb`).
- ABL appends `root=PARTUUID=<system_a> skip_initramfs ro init=/init` to
  the command line even on `fastboot boot`. The shared init runs as PID 1
  regardless, so it needs no change.

## Stock facts (2026-11-04, before the port)

- Model `ONEPLUS A6000`; fastboot `product` `sdm845`, `variant` `SDM UFS`;
  `slot-count` 2; `max-download-size` 805306368 (768 MiB).
  `FASTBOOT_PRODUCT=sdm845` is the SoC name, not the phone's: any SDM845
  phone may report it, so it never identifies this phone by itself.
- Bootloader unlocked, EDK2-based ABL; `qcom,msm-id` 0x141
  (`androidboot.platform_id=321`).
- Boot images: Android boot image header v0, page size 4096, gzip kernel
  with the DTB appended; no `vendor_boot`, no `init_boot`. The header
  offsets are in `device.conf`.
- UFS: `userdata` is `sda17` (fastboot reports it as f2fs); `boot_*`, `dtbo_*`
  and `vbmeta_*` are on LUN `sde`.
- Panel: Samsung `sofef00` command-mode DSI, 1080x2280.

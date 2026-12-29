<!-- SPDX-License-Identifier: MIT -->
# OnePlus 6 (enchilada): firmware from the phone's own partitions

Status (2026-12-13): `tools/nv-backup --firmware` and
`tools/extract-vendor-firmware -d enchilada` are written and tested on a
laptop, and the runbook (F0-F5) ran on one phone: every remote processor,
the GPU's zap shader, IPA, Wi-Fi and Bluetooth came up on the phone's own
firmware (Results, below). Discussion:
[#432](https://github.com/omamobile/omamobile/issues/432).

The remote processors, the GPU's zap shader, IPA and Bluetooth need
firmware that OnePlus signed for this phone. Omamobile doesn't ship it.
The owner's laptop reads it from the phone's own partitions, or from a
stock OxygenOS image, and puts it where the kernel looks first:
`/usr/lib/firmware/updates`, which no package owns. Reading it mounts and
writes nothing on the phone.

## The files

| What the kernel (or the modem) asks for, under `qcom/sdm845/OnePlus/enchilada/` unless named | Who asks | Read from |
| --- | --- | --- |
| `adsp.mbn`, `cdsp.mbn`, `slpi.mbn` and their `.bNN` | the ADSP, CDSP and SLPI (`qcom_q6v5_pas`) | `modem_a`: `image/{adsp,cdsp,slpi}.mdt` and `.bNN` |
| `mba.mbn`; `modem.mbn` and its `.bNN` | the modem (`qcom_q6v5_mss`) | `modem_a`: `image/mba.mbn`, `image/modem.mdt` and `.bNN` |
| `venus.mbn` and its `.bNN` | the video codec (`venus`) | `modem_a`: `image/venus.mdt` and `.bNN` |
| `wlanmdsp.mbn` | the modem, for its WLAN firmware, through `tqftpserv` | `modem_a`: `image/wlanmdsp.mbn` |
| `a630_zap.mbn` and its `.bNN` | the GPU's zap shader (`msm`) | `vendor_a`: `firmware/a630_zap.mdt` and `.bNN` |
| `ipa_fws.mbn` and its `.bNN` | IPA (`ipa`) | `vendor_a`: `firmware/ipa_fws.mdt` and `.bNN` |
| `qca/OnePlus/enchilada/crnv21.bin` | Bluetooth's NVM (`btqca`) | `bluetooth_a`: `image/crnv21.bin` |
| `qca/crbtfw21.tlv`, in place of linux-firmware's | Bluetooth's rampatch (`btqca`) | `bluetooth_a`: `image/crbtfw21.tlv` |

The names are the `firmware-name` values of the mainline device tree
(`sdm845-oneplus-common.dtsi`). `modem_a` holds a FAT file system,
`bluetooth_a` too, `vendor_a` ext4; slot A is stock's.

**Split images stay split.** Each `.mdt` is installed under its `.mbn`
name with its `.bNN` beside it, as for the Xiaomi Mi 8. The kernel's
loaders read each segment from the `.bNN` named after the `.mbn`
(`mdt_loader` for most, `q6v5_mss` for the modem), so nothing merges them,
on the laptop or on the phone. `extract-vendor-firmware` checks every split
image as those loaders will read it: an ELF32 file holding its program
headers, its hash segment in it or beside it, and a `.bNN` of exactly the
segment's size for each segment loaded from one.

**Not copied, on purpose:**

- `modem_pr/`, the modem's carrier configurations. The modem asks
  `tqftpserv` for `modem_pr/mcfg/configs/mcfg_sw/mbn_sw.dig` and
  `mcfg_hw/mbn_hw.dig` at boot, gets "not found" with every firmware set
  tried so far, and Wi-Fi works without them. They wait for cellular work.
- `*.jsn`, the remote processors' protection-domain maps: the kernel's own
  `qcom_pd_mapper` (`CONFIG_QCOM_PD_MAPPER`, a module in the 7.3.7 kernel
  used here) has SDM845's domains built in. The 2026-12-12 boots below
  read their firmware from a directory without any `.jsn` and brought up
  every remote processor and Wi-Fi.
- The GPU's `a630_sqe.fw` and `a630_gmu.bin`, and ath10k's board data:
  linux-firmware's.
- `dsp_a`, the DSPs' userspace libraries: nothing uses them yet.

## On the laptop

1. Read the three partitions from the running phone, read-only:

   ```sh
   tools/nv-backup -d enchilada --firmware ~/enchilada-firmware-src
   ```

   As for the radio backup, each partition is found by `PARTNAME`, must be
   read-only and unmounted, is copied in chunks and checked against a
   second read on the phone. `modem_a` is 120 MiB and `bluetooth_a` 1 MiB
   on this phone; `vendor_a` is the big one. The copies are the phone
   maker's firmware: keep them private.
2. If a custom ROM replaced `vendor`, put a stock OxygenOS image's
   `vendor.img` (from its `payload.bin`) into that directory: a `P.img` is
   taken before a `P_a.img`. `modem.img` and `bluetooth.img` work the same
   way, so a directory holding only a stock image's three partitions works
   too.
3. Extract (needs mtools, e2fsprogs' `debugfs` and python3; `simg2img` for
   a sparse `vendor.img`):

   ```sh
   tools/extract-vendor-firmware -d enchilada -o out/enchilada-firmware ~/enchilada-firmware-src
   ```

   It refuses a `vendor` whose `build.prop` doesn't say
   `ro.product.vendor.device=OnePlus6` and a modem image whose
   `verinfo/ver_info.txt` names no SDM845 build; `-f` takes them anyway.
   The checksum list, `vendor-firmware.sha256`, is the manifest.
4. Install and check it: runbook step F3.

## Runbook

Each step needs the owner's go. Read-only steps come first.

| Step | Risk | Commands | Expect (Pass) | Stop condition | Rollback |
| --- | --- | --- | --- | --- | --- |
| F0 | none (laptop) | `tools/nv-backup -d enchilada --list` | `firmware sources, with --firmware (FIRMWARE_PARTS): modem_a bluetooth_a vendor_a` | anything else | none |
| F1 | none: `dd` reads only | `tools/nv-backup -d enchilada --firmware DIR` | `Firmware partitions copied`, three partitions, each `verified against the phone` | any refusal (a partition writable or mounted means the storage guard isn't holding: stop and ask) | delete `DIR` |
| F2 | none (laptop) | `tools/extract-vendor-firmware -d enchilada -o OUT DIR` | `Modem image: SDM845.…`, `Mapped OnePlus 6 firmware: …` | any refusal | delete `OUT` |
| F3 | low: files on `userdata`'s root only | `tar -C OUT --owner=0 --group=0 --numeric-owner -cf - usr \| tools/phone-ssh 'tar -C / -xf - --no-same-owner --no-overwrite-dir'`, then `tools/phone-ssh 'cd /usr/lib/firmware/updates && sha256sum -c --quiet' < OUT/vendor-firmware.sha256` | the second command prints nothing and exits 0 | any mismatch | `tools/phone-ssh 'rm -r /usr/lib/firmware/updates/qcom/sdm845/OnePlus/enchilada /usr/lib/firmware/updates/qca/OnePlus/enchilada /usr/lib/firmware/updates/qca/crbtfw21.tlv'` |
| F4 | medium: new firmware in every remote processor | reboot (never stopping the MPSS: [#1357](https://github.com/omamobile/omamobile/pull/1357)), then `fastboot boot` an image whose command line has no `firmware_class.path` (one is searched before `updates/`) and has `firmware_class.dyndbg=+p` | `dmesg` has `Loading firmware from /lib/firmware/updates/…` for each `.mbn`, each loaded `.bNN` and both Bluetooth files; `remote processor adsp is now up`, `cdsp`, `slpi` and `4080000.remoteproc`; `IPA driver setup completed successfully`; no zap shader error; ath10k's `fw_build_id` is this phone's WLAN build; `wlan0: associated` | a remote processor that crashes or never comes up, an `error -2 loading`, `failed to load segment` or `truncated` line | boot the previous image, or F3's rollback and a reboot |
| F5 | none | `bluetoothctl show`, `dmesg \| grep -i qca` | the controller is listed and powers on | see the Bluetooth note | F3's rollback of `qca/` |

**Bluetooth:** with linux-firmware's rampatch (`crbtfw21.tlv`) and this
phone's NVM, every boot logged so far, on 7.1 and 7.3.7 kernels, failed
the controller's setup: `QCA TLV with error stat 0x0 rtype 0x4 (0x5)`
while the rampatch went down, then `Opcode 0x0c03 failed: -110`. The
phone's own rampatch is a different file from linux-firmware's, and with it
the setup completes (Results, 2026-12-13). The controller then waits
unconfigured for a public address (`btmgmt config`: `missing options:
public-address`), so `bluetoothctl` lists none until one is set; nothing
sets it on this phone yet. Don't unbind and rebind `hci_uart_qca` to
retry on 7.3.7: after a failed setup, an unbind oopsed (a NULL pointer
dereference in `debugfs_remove()`, called from `qca_close()`), and the
unbinding task died holding the device's lock, which a reboot's
`device_shutdown()` takes too: the reboot after it never reached fastboot
(100 s, the USB gadget still enumerated) and needed a forced restart.
Test by rebooting instead.
By the code, the oops is not the firmware's: in 7.3.7
`hci_uart_unregister_device()` frees the HCI device first, whose release
removes its whole debugfs directory, `ibs` included, and only then calls
the protocol's close, where `qca_close()` removes `ibs` again through the
pointer it kept (added by "Bluetooth: hci_qca: fix use-after-free in ibs
debugfs files", in 7.3.7 from stable). Mainline closes the protocol first
since 21139b3ac62a ("Bluetooth: hci_serdev: Fix use-after-free in
hci_uart_unregister_device()"); the stable trees lack it, reported to
stable@ on 2026-12-12.

## Results

**2026-12-13, laptop only.** The tests: `tests/extract-vendor-firmware`
and `tests/nv-backup`. One run on a real phone's images: `modem_a` and
`bluetooth_a` copied from the phone, OxygenOS 9 (`ver_info.txt`:
`SDM845.LA.2.0.c1-00006-STD.PROD-1.186223.1.216073.1`), and an ext4 image
holding that phone's `vendor` firmware files, read by mtools 4.0.50 and
debugfs. 95 files were staged. Merged with a pil-squasher port, the five split images
from `modem_a` are byte for byte the merged files that booted that phone
three times on 2026-12-12 (from a directory named by `firmware_class.path`:
all four remote processors up, Wi-Fi on the phone's own WLAN build), and
`mba` and `wlanmdsp` are the same files; the two from `vendor` are the
merged zap shader and IPA firmware added for the third of those boots
(no zap shader error, IPA set up). Both FAT volumes have 4 KiB sectors,
and `bluetooth_a`'s says it is 64 MiB, in a 1 MiB partition; mtools 4.0.50
read every file needed from both, with and without the
`MTOOLS_SKIP_CHECK=1` the tool sets, and the test suite reads a FAT16
image with 4 KiB sectors cut short in the same way.

**2026-12-13, on the phone** (7.3.7, the runbook; F4 on two boots, the same both times):

- F1: `modem_a`, `bluetooth_a` and `vendor_a` (1145 MiB) copied over Wi-Fi
  in 5 min 26 s, each verified against the phone. F2: 95 files. F3: all 95
  verify on the phone.
- F4: 81 files read from `/lib/firmware/updates`: every `.mbn` the kernel
  loads, the `.bNN` it needs and both Bluetooth files. `.b00` and `.b01`
  are not asked for (their contents are in the `.mdt`), and `wlanmdsp.mbn`
  goes through `tqftpserv`. ADSP, CDSP, SLPI and the modem up, IPA set up,
  no zap shader error, ath10k on WLAN.HL.2.0.c8-00041, `wlan0` associated,
  no failed unit.
- F5: `QCA setup on UART is completed`, the first time on this phone.
  With a locally administered address set by hand (`btmgmt public-addr`),
  the controller powered on and a 12 s scan found 3 devices. Pairing and
  audio weren't tried.

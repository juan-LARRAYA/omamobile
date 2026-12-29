<!-- SPDX-License-Identifier: MIT -->
# Modem and GNSS plan (cusco / SM6450)

Status (2026-12-26): **the modem starts and GNSS gives a position, from RAM, with the
radio off**.

Goal: a fix. Calls and data come later.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The addresses, interrupts and links of the modem and of the IPA in the stock device
  tree match Milos. The IPA is version 5.2.
- [V] The modem firmware is in `modem_a`, which is ext4 here, not FAT.
- [V] `fsg_a` is ext4 too. Android mounts all of it at `/vendor/fsg`, and the modem asks for
  its radio configuration there: `/readonly/vendor/fsg/mcfg_sw/mbn_sw.dig`. `tqftpserv` does
  not know that path and needs a small change.
- [V] `mcfg_hw/mbn_hw.dig` is missing on Android as well.
- [V] The power table of the modem rail ends at level 320.
- [V] The location service refuses to register a client that gives no name and type (QMI
  fields `0x10` and `0x11`). It answers with error 48.
- [V] GNSS works without going online.

## Safety

- The modem works on copies of `modemst1`, `modemst2`, `fsc` and `fsg_a` in RAM:
  `rmtfs -r -o <directory>`. Never point it at the partitions, and never use `-P`.
- Load the IPA driver before starting the modem, as the dodge port does.
- Turn crash recovery off, and never stop the modem: stopping it restarted a dodge. Reboot
  the phone instead.
- Do not go online yet. See the open questions.
- Never print or publish the IMEI, the card IDs or the coordinates.

## Runbook

1. Boot from RAM a kernel without storage drivers.
2. Copy into RAM the modem and IPA firmware, the contents of `fsg_a`, and the four partition
   copies, all taken from the phone, the partition copies after its last stock Android boot.
   Create `/var/lib/tqftpserv`.
3. Load `rmtfs_mem` and `ipa`, and wait for `IPA driver setup completed successfully`.
4. Write `disabled` to the `recovery` file of the modem's remoteproc.
5. Start `rmtfs -r -o <directory>` and `tqftpserv`, then the modem.
6. Read the mode with `qmicli -d qrtr://0 --dms-get-operating-mode`.
7. Start a location session over QMI, with the client name and type, and wait. Put the phone
   where it sees the sky.

## Results

- [V] The modem is running 1.1 s after the start and offers its QMI services. It stayed up
  for 12 minutes, with the cable out for part of them.
- [V] From a cold start near open sky, the first position came after 81 s. About 650 reports
  followed, one per second, with an estimated error of 4 to 10 m. This is the modem's own
  estimate; the position was not compared with a map.
- [V] Indoors, the first try of the day gave a position in seconds and later ones gave none.
  [I] The first one used satellite data that Android had left behind.
- [V] The four partition copies keep their checksums after the run. `rmtfs -r` makes sure of
  that: it keeps the modem's writes in its own memory and drops them. What the modem tried to
  store was not recorded.

## Open questions

- After reading its configuration the modem reports the mode `shutting-down` and stays
  there. [I] It is asking for a restart to apply it. Solve this before going online.
- The list of visible satellites never arrives, so the number in view is unknown.
- The interconnect paths of the IPA are not described, because the kernel has no driver for
  those buses on this SoC. `dtbs_check` reports them.
- Not tested: registration, calls, SMS, data, and the modem during a sleep.
- Nothing is packaged, and no position reaches the desktop yet.

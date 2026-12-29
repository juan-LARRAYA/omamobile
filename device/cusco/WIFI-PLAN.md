<!-- SPDX-License-Identifier: MIT -->
# Wi-Fi plan (cusco / SM6450, WCN3990 through the WPSS)

Status (2026-12-25): **Wi-Fi scans, connects and carries traffic**, from RAM, with
the modem and the ADSP off.

Goal: a WLAN interface that scans, then one that connects and carries traffic.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The stock device tree describes a WCN3990 at `0x22800000`, behind the
  apps SMMU (stream `0x4c0`, mask 1), with 12 copy engine interrupts.
- [V] Its firmware does not run on the modem, as on most WCN3990 phones. It
  has its own processor, the WPSS: loader at `0x08a00000`, memory at
  `0x85300000`, 25 MiB, PAS id 6. [I] The modem can stay off.
- [V] The WPSS has the PAS id, crash item, SMP2P items and host id of SC7280,
  which mainline supports. Stock votes `cx` and `mx` at level 384 for it, as
  for the ADSP.
- [V] The firmware shares 3 MiB with Linux at `0x82a00000`. The base device tree
  says 12 MiB, and the board overlay changes it. The stock driver does not
  reassign that memory, hence `qcom,msa-fixed-perm`.
- [V] The phone's own `modem_a` holds `wpss.mdt` (WLAN.HL.3.4.3) and the board
  file `bdwlan_cusco_ipa.bin`. They stay private.
- [V] GPIO 34 drives an antenna switch, low by default.

| Supply | Rail | Stock request |
| --- | --- | --- |
| Main logic | PM6450 L11B | enabled at the initial 0.348 V vote; the driver sets no voltage. Linux votes 0.344 V, the step below |
| Crystal | PM6150L L1E | 1.8 V |
| RFA | PM6450 L14B | 1.304 V |
| Antenna 0 | PM6150L L10E | 3.0 V, up to 3.312 V |
| Antenna 1 | PM6150L L11E | 3.0 V, up to 3.312 V |

[I] The WPSS firmware raises L11B with a vote of its own.

## Design

- `qcom_q6v5_pas` starts the WPSS and `ath10k_snoc` drives the radio. Both are
  mainline.
- The device tree adds SMP2P, the WPSS, the five rails and the Wi-Fi node.

## Risks

- A wrong rail voltage can damage the radio. Only the stock values above are
  used, and each rail is limited to them.
- A wrong memory region ends in a hypervisor fault and a restart.
- The `cx` and `mx` votes are missing, as for the ADSP: the WPSS may not start.

## Runbook

1. Boot from RAM, without storage drivers. Start the WPSS alone, with the five
   rails untouched. Watch the log and the temperature for two minutes.
2. In another boot, enable the rails and load `ath10k_snoc`. Expect `wlan0`.
3. Scan. Keep network names and addresses out of the repository.
4. Connect, and measure traffic, only after the owner agrees.
5. Stop and return to Android on a firmware crash loop, an SMMU fault, or if
   the battery passes 45 C.

## Results

- [V] The WPSS starts without votes from Linux on `cx` and `mx`, and ran alone
  for two minutes. USB stayed up.
- [V] `ath10k_snoc` reports `WLAN.HL.3.4.3-00488` and creates `wlan0` about five
  seconds after the WPSS starts.
- [V] Two scans found the same five networks, three at 2.4 GHz and two at
  5 GHz, the strongest at -43 dBm. No firmware crash and no SMMU fault.
- [V] It joined the owner's WPA network at the first try and got an address by
  DHCP: 10 of 10 pings, 17 ms on average, 94.5 Mbit/s down over 90 MB and
  73.8 Mbit/s up over 21 MB, at -46 dBm.
- [V] The clean branch gave 73 Mbit/s down and 28 up. Stock Android, minutes
  before on the same 2.4 GHz network, gave 54, 9 and 75 Mbit/s down.
- [V] In ten minutes, 800 pings lost none and the WPSS stayed up.
- [V] The factory MAC address is in the `utags` partition, as `wifi_mac`. Set
  with `ip link`, it works; it matches the one that Android uses.

## Open questions

- The driver finds no MAC address and picks a random one. The installed system
  has to read it from `utags`, read-only.
- The log repeats `chan info: invalid frequency 0 (idx 41 out of bounds)`.
- The regulatory domain is the default, US.
- What GPIO 34, the antenna switch, changes.
- Not tested: traffic at 5 GHz, Wi-Fi next to the ADSP, and suspend.

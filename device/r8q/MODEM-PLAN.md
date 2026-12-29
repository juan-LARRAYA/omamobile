<!-- SPDX-License-Identifier: MIT -->

# Modem & Cellular — Samsung Galaxy S20 FE (`r8q`)

**Status:** **LTE packet data, registration, SMS, SIM PIN unlock, and hardware GNSS verified (2026-12-13)** on daily kernel `7.3.0-rc6-omamobile-push1-g5e73b5c96309` (`5e73b5c96`) + `omamobile-device-r8q` `0.1.41-1`. All NV/calibration partitions stay read-only (`ro=1`); modem units stay opt-in. Remaining work: in-call voice audio (`qcom,voice-mhi-audio` / `q6voice`).
**Last Updated:** 2026-12-13

---

## 1. Safety Rules (Mandatory)

- **NV partitions stay read-only (`ro=1`) and are never written from Linux.** `device/r8q/device.conf` guards `efs`, `sec_efs`, `persist`, `modemst1/2`, `fsg`, `fsc`, `mdm1m9kefs1/2/3/c`, `mdmddr` (`NV_BACKUP_EXTRA`: `param`, `steady`, `devinfo`). `UFS_RW` stays `userdata` only.
- **Verify guard & off-repo backup before/after modem work:**
  ```sh
  tools/phone-ssh 'r8q-preflight --json'                     # ufs_guard.ok == true (77 UFS partitions read-only)
  tools/nv-backup -d r8q --check ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
  ```
  Expect 14/14 `SAME` (`param` differs after flashes/boot-success marks). Take a fresh read-only backup after any stock/LineageOS boot.
- **RAM-only EFS:** `rmtfs` runs read-only (`-r`), and `omamobile-r8q-modem-efs.service` handles AP-hosted Sahara EFS dumps in tmpfs (`/run/omamobile/sdx55-efs`) only. Never commit or paste EFS dumps, IMEIs, SIM PINs, or phone numbers.
- **Single-slot flashing:** Until `#1241` is settled, `recovery` (`/dev/sda24`) is written only from Download Mode by the owner (see [PORT-PLAN.md](PORT-PLAN.md)).

---

## 2. Verified Hardware & Kernel Architecture

SM8250 has no on-die `remoteproc_mpss`; `r8q` (`androidboot.baseband=mdm`) uses an external flashless **Qualcomm Snapdragon X55M (`SDX55M`)** over PCIe2 + MHI.

| Layer | Verified Configuration |
|---|---|
| **PCIe2 & PHY** | `&pcie2` (`1c10000.pcie`, `perst` GPIO 85, `clkreq` GPIO 86, `wake` GPIO 87) + `&pcie2_phy` (`1c16000.phy`, `vreg_l5a_0p88`, `vreg_l9a_1p2`); endpoint `0002:01:00.0` `[17cb:0306]` subsys `[17cb:010c]`. |
| **Modem GPIOs** | `mdm2ap`: TLMM GPIO 1 (`err_fatal`), GPIO 3 (`status`). `ap2mdm`: TLMM GPIO 56 (`status`), GPIO 57 (`err_fatal`), PMIC GPIO 7 (`ap2mdm_errfatal2`). |
| **PCIe2 MSI** | `qcom,pci-msi` / GICv3 MBI doorbell (`0x17a10040`, 32 SPIs mapped via `iommu_dma_prepare_msi()`, `CONFIG_QCOM_PCI_MSI=y`) attached as `msi-parent` on `&pcie2`; PCIe0 (QCA6390 Wi-Fi) keeps DWC iMSI-RX. |
| **MHI Channels & Rings** | Stock-aligned r8q profile in `drivers/bus/mhi/host/pci_generic.c` (`6d11128f6`): `SAHARA` `2/3`, `DIAG` `4/5`, `EFS` `10/11`, `QMI1` `16/17`, `IP_CTRL` `18/19`, `IPCR` `20/21`, `DUN` `32/33`, `IP_HW0` `100/101` (`mhi_net` -> `mhi_hwip0`, 16 KiB MRU) on `ER4` (`1024`) / `ER5` (`2048`) `MHI_EVENT_CONFIG_HW_DATA`; 29-bit DMA mask, `no_aspm`/`no_m2`/`no_m3`, `sfr_len=256`, `poll_events`, `sbl_quirks`, `async_recovery`. |
| **WWAN & QRTR Kernel** | `mhi_wwan_ctrl.c` (`f59341a6b`, `f453f22eb`): maps `SAHARA`/`EFS` to `/dev/wwan0sahara{0,1}` and sends the 20-byte `MHI_IP_CTRL_CMD_SER` DTR set/clear on `QMI` open/close. `net/qrtr/af_qrtr.c` (`aa58cbf88`, `2f99b1265`): replays `HELLO` and fans out `QRTR_PORT_CTRL` replies/broadcasts to both bridged nodes (`Node 2` `apps.mbn`, `Node 3` `MPSS`). `CONFIG_RMNET=m` provides `qmapmux*` QMAPv5 links. |
| **Firmware Staging** | Extracted read-only from `/dev/sda20` (`modem`, `ro=1`) via `tools/r8q-extract-firmware` into `/lib/firmware/qcom/sdx55m/` (`sbl1.mbn`, `apps.mbn`, `qdsp6sw.mbn`, etc.) and `/lib/firmware/qcom/sm8250/samsung/r8q/modem_pr/`. Sahara image IDs: `6` apps, `8` qdsp6sw, `9/34` mdmddr, `16/17/20` mdm1m9kefs1/2/3, `21` sbl1, `23` aop, `25` tz, `33` hyp, `36` multi_image_qti, `38` xbl_cfg, `40` apdp, `41` devcfg, `42` sec. |

---

## 3. Userspace Stack (`omamobile-device-r8q 0.1.41-1`)

All SDX55M loader/EFS units stay opt-in (unenabled in `multi-user.target.wants`); WDA setup is hardware-triggered only when the SDX55M QMI port appears. See [MODEM-USERSPACE.md](MODEM-USERSPACE.md) for base daemon details.

| Component | Path / Package | Role |
|---|---|---|
| Sahara SBL loader | `omamobile-r8q-modem-sahara.service` (`r8q-sahara`, `Type=exec`) | Streams `/lib/firmware/qcom/sdx55m/*` over `/dev/wwan0sahara0` asynchronously at boot (`ConditionPathExists=.../apps.mbn`). |
| Sahara EFS listener | `omamobile-r8q-modem-efs.service` (`r8q-sahara --idle 0`) | Services AP-hosted EFS writebacks on `/dev/wwan0sahara1` into tmpfs (`/run/omamobile/sdx55-efs`) without touching UFS. |
| QRTR TFTP & RMTFS | `tqftpserv` (`10-r8q-tqftpserv.conf`), `rmtfs -r -P -v`, `pd-mapper` | `TQFTP_QRTR_VERSION=3` (raw wire instance `0x0003`) serves `modem_pr` to MPSS (`Node 3`); `rmtfs -r` stays read-only. |
| Udev rules | `77-mm-r8q-ignore.rules` | Sets `ID_MM_PORT_IGNORE=1` on `wwan*sahara*` and triggers `omamobile-r8q-modem-wda.service` when `wwan*qmi*` (`17cb:0306` / `mhi-pci-generic`) appears. |
| PCIe EP4 WDA helper | `r8q-modem-wda` + `omamobile-r8q-modem-wda.service` | Idempotently configures `ep-type=pcie,ep-iface-number=4` to `raw-ip` + `qmapv5` (`dl-max-datagrams=32`, `dl-datagram-max-size=16384`, matching `mhi_net` MRU). Persists across QMI close / DTR clear. |
| ModemManager drop-in | `ModemManager.service.d/10-r8q.conf` | Runs `ExecStartPre=-/usr/bin/timeout 20 /usr/lib/omamobile/r8q/r8q-modem-wda` and `ModemManager --test-multiplex-requested` (checked with ModemManager 1.24.2), ensuring `NetworkManager` bearers use `rmnet` (`qmapmux1.0@mhi_hwip0`) with `QMI_WDS_BIND_MUX_DATA_PORT(pcie, 4)`. |
| GNSS backend | `omamobile-gnss` (`0.2.12+`) | Calls `--loc-inject-time` + `--loc-set-engine-lock=none` on `/dev/wwan0qmi0` so `ModemManager` streams hardware NMEA (`$GPGSV`/`$GPGGA`/`$GPRMC`) to GeoClue. |

---

## 4. Verification Matrix

| Subsystem | Status | Verified Evidence |
|---|---|---|
| Storage guard & NV | ✅ Verified | `r8q-preflight`: 77 UFS partitions `ro=1`; `nv-backup --check`: 14/14 `SAME` (`param` expected-diff). |
| PCIe2 + MBI MSI | ✅ Verified | `0002:01:00.0` enumerated; MBI MSI lines active (`bhi` + ER0–ER5). |
| Sahara -> Mission Mode | ✅ Verified | Clean `EE: MISSION MODE`, `M0`, zero `remotefs_sahara.c:850` NOC resets across repeated EFS writebacks. |
| QRTR / TFTP / RMTFS | ✅ Verified | `qrtr-lookup` lists all Node 1/2/3 services; `tqftpserv` (`TQFTP_QRTR_VERSION=3`) serves `modem_pr`. |
| SIM, LTE reg, SMS | ✅ Verified | SIM PIN unlock (UI & `mmcli`), LTE home registration (`Vodafone.de`, `26202`), SMS received via `ModemManager` / `omatel-agent`. |
| LTE Packet Data | ✅ Verified (2026-12-13) | Cold-boot simulation on `5e73b5c96` + `omamobile-device-r8q 0.1.41-1`: udev triggered `r8q-modem-wda` (`qmapv5`, `16384`, 80 ms); `nmcli con up "Mobile Data"` (`web.vodafone.de`) brought up dual-stack `qmapmux1.0@mhi_hwip0` across repeated connect/disconnect cycles; live IPv4 UDP `1.1.1.1:53` (`34.7 ms`), IPv4 TCP `1.1.1.1:53` (`76.8 ms`), IPv6 UDP `2606:4700:4700::1111:53` (`40.0 ms`); 0 errors/drops; `IRQ 247` (ER4) = `841`, `IRQ 248` (ER5) = `58`; `omamobile-mobile-network status` `data.up: true`. |
| Hardware GNSS | ✅ Verified (2026-12-02) | Live NMEA via `ModemManager` after `--loc-set-engine-lock=none` (13 satellites indoors, 26–28 dB-Hz). |
| In-call Voice Audio | ⏳ Pending | Call signaling/UI works; PCM audio requires mainline `qcom,voice-mhi-audio` / `q6voice` + `VoiceCall` UCM2 + `callaudiod`. |

**Cold-reboot check (not yet run — cold-boot simulation only):** power the phone fully off, power it back on without touching the modem, then confirm `systemctl status ModemManager` is active (not killed by the bounded `ExecStartPre`), `journalctl -u omamobile-r8q-modem-wda` shows `qmapv5`/`16384` configured, and `nmcli con up "Mobile Data"` brings up `qmapmux1.0@mhi_hwip0` with live traffic.

---

## 5. Bring-Up History & Resolved Issues

Full chronological logs from bring-up remain in git history; the last full uncompacted version is on `main` at `git show e698a3641:device/r8q/MODEM-PLAN.md`.

| Date | Milestone / Investigation | Root Cause & Resolution |
|---|---|---|
| 2026-11-17 | Phase 1–4 (`pcie2`, BHI, MSI) | `0002:01:00.0` matched `foxconn-sdx55` (`.fw = NULL`) and DWC iMSI-RX faulted behind `apps_smmu`. Added `samsung,r8q` BHI profile + `qcom,pci-msi` GICv3 MBI doorbell driver; MSI delivery proven. |
| 2026-11-18 | SD-card brownout on microSD root | Powering SDX55M browns out the shared 3.3 V rail and drops `mmc0` (`sdhc_2`). Native UFS `/dev/sda36` root avoids the issue completely. |
| 2026-11-19–22 | Mission Mode +32 s NOC crash (`remotefs_sahara.c:850`) | Two bugs isolated via async-HDLC DIAG (`tools/r8q-modem-diag`): (1) `libqrtr` packed `(instance << 8) \| version`, whereas MPSS TFTP expects raw wire `0x0003` -> `TQFTP_QRTR_VERSION=3`; (2) `af_qrtr.c` overwrote `dst_node_id` on `QRTR_PORT_CTRL`, starving bridged `Node 3` -> multi-node routing patch (`2f99b1265`). |
| 2026-11-25 | `[mdm-05]` First LTE data (`mhi_hwip0`) | Aligned MHI channels (`EFS 10/11`, `QMI1 16/17`, `IP_CTRL 18/19`, `IP_HW0 100/101`, `ER4/ER5`), added `IP_CTRL` DTR set/clear and `poll_work` recovery reschedule. Verified SIM unlock, `ModemManager`, and `ping 1.1.1.1` (`22.0 ms`) with manual `mux-id=0,ep-type=pcie,ep-iface-number=4`. |
| 2026-12-02 | SMS, SIM PIN UX & GNSS | Confirmed live SMS (`omatel-agent`), in-UI SIM PIN unlock, hardware GNSS via `ModemManager`, and scoped voice audio (`qcom,voice-mhi-audio`). |
| 2026-12-13 | LTE data path stuck (ER4/ER5 idle, `start-network` timeout) | Ruled out MCFG fetch, `sbl_quirks`/`async_recovery`, and boot-time `qrtr` `-EAGAIN` noise. Found two `ModemManager 1.24.2` gaps: (1) `multiplex=none` skips `WDS Bind Mux Data Port(pcie, 4)`, leaving `IP_HW0`/ER4/ER5 unbound; (2) `multiplex=requested` binds `pcie/4` + `qmapmux1.0` (`rmnet` QMAPv5) but omits `Endpoint Info` (`TLV 0x17`) in `WDA Set Data Format`, leaving `pcie/4` in raw-ip. Also explained `qmicli -p` timeout (`qmi-proxy` releases CIDs when a client exits). Fixed permanently in `omamobile-device-r8q 0.1.41-1` (`r8q-modem-wda` + `ModemManager --test-multiplex-requested`). |

---

## 6. Operational Gotchas

- **Dual MHI controllers in debugfs:** QCA6390 Wi-Fi (`ath11k_pci`, `0000:01:00.0`) also creates `/sys/kernel/debug/mhi/mhi*`. Identify the modem by a modem-only channel (`SAHARA`/`DIAG`/`IPCR`), never assume `mhi0`.
- **AER slot reset -> EDL:** If a crash triggers `mhi_pci_reset_prepare()` (`mhi_soc_reset()`), the modem may land in EDL and subsequent probes fail with `-110`. Recovery requires a full power-cycle so S-Boot re-initializes SBL.
- **`qmi-proxy` CID lifetime:** `qmicli -p --client-no-release-cid` does not preserve a WDS CID across separate `qmicli` processes because `qmi-proxy` releases a Unix client's CIDs on disconnect (`InvalidClientId` -> subsequent `Start Network` times out). Run multi-step QMI sequences in a single client/process or via `ModemManager`.
- **Boot-time `qrtr` messages:** One `failed to announce new service` / `failed while handling packet from 2:-2` at Mission Mode entry is expected `-EAGAIN` noise before `aa58cbf88`'s `HELLO` replay completes.
- **Carrier prepaid filtering:** On a Vodafone DE / Lidl Connect prepaid SIM with no active data option, the carrier PGW allows UDP/TCP port 53 (`1.1.1.1:53`, `8.8.8.8:53`, `2606:4700:4700::1111:53`) while dropping ICMP and TCP 80/443. Check `QMI_WDS_GET_PACKET_STATISTICS` (`tx_ok`/`rx_ok`) and port 53 to distinguish carrier filtering from an MHI/modem issue.

---

## 7. Next Work

- **In-call voice audio:** Bring up `qcom,voice-mhi-audio` (`voice_mhi_audio` / `voice_mhi_voting` from stock `live.dts`) and `q6voice` in `sound/soc/qcom/qdsp6/`, then wire `VoiceCall.conf` UCM2 and `callaudiod`.

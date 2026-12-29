<!-- SPDX-License-Identifier: MIT -->
# Pixel 10 (`mustang` / `rango`) Samsung `S5400i` Modem & VoLTE Bring-Up Plan

Stage 1 reference for bringing `omamobile-modem` and `omamobile-modem-sit` up on
Pixel 10 (`mustang`, Pixel 10 Pro XL) and Pixel 10 Pro Fold (`rango`), SoC `laguna`
(Tensor G5), based on read-only stock Android 17 (`CP3A.261005.005`) artifacts.
No kernel/userspace modem mutation or live call test has run on Laguna yet.

## 1. Userspace SIT & AIMS Compatibility

Stock `ShannonIms.apk` and `libsitril.so` on `mustang` (`S5400i`) preserve the
core SIT / AIMS wire protocol documented on `cheetah` (`S5300`) and implemented
in `packages/omamobile-modem-sit/lib/{ims,bringup,data_call,sit_names}.py`:

- All `16` documented core RIL / OEM message IDs (`OEM_SET_CARRIER_CONFIG_MANIFEST`
  `0x4600`, `OEM_IND_CARRIER_CONFIG_STATUS` `0x4601`, `OEM_IND_CARRIER_CONFIG_SIM_INFO`
  `0x4602`, `REQ_AIMS_*` `0x0d07` / `0x0d08` / `0x0d38` / `0x0d39`, etc.) match.
- `ImsRilHelper.RilMessageId` expands to `156` enums and `HiddenMenuBuilder` expands
  to `62` TLV tags on `S5400i`; `HiddenMenuBuilder` tags `519..533` and `772..788`
  already used by `omamobile-modem-sit/lib/ims.py` remain compatible.

## 2. Kernel & Link Prerequisites (`omamobile-modem`)

1. Enable Laguna modem link/control modules (`device/mustang/overlays/s5400-modem.dtso` /
   `device/rango/overlays/s5400-modem.dtso`, exposing the CP IPC character nodes and
   `rmnet0..29`):
   - `spmi-bitbang`
   - `s5910-spmi`
   - `cp-pmic-spmi`
   - `pcie-gs201-cp` (or Laguna CP PCIe RC binding)
   - `cpif`
2. Stage stock read-only `/vendor/firmware/modem*` + `carrierconfig` into the
   modem vendor chroot (`omamobile-vendor-chroot`), keeping EFS backups verified
   before boot and keeping `60-omamobile-modem-nv-ro.rules` enforced so NV /
   calibration partitions remain read-only.
3. Add device `vendor/omamobile/modem-sit.conf.d/50-{mustang,rango}.conf` and
   systemd drop-ins mirroring `omamobile-device-cheetah` once `cbd` + `rfsd`
   bring the `S5400i` CP to `ONLINE`.

## 3. Google Fi (`310/260`, IMSI Prefix `31026097`) Notes

- Stock `CarrierSettings` `fi_tmo_us` matches by `imsi=31026097` / `gid1=4276`
  before generic T-Mobile `310/260` (`fast.t-mobile.com`) and ships zero inline
  APNs, relying on MVNO carrier matching to select:
  - Internet + initial attach: `h2g2` (`default,supl,mms,fota,cbs,ia`, IPv6 / IPv4 roaming)
  - Tethered: `h2g2-T` (`dun`)
  - IMS: `ims` (`ims`, IPv6 / IPv4v6 roaming)
- `packages/omamobile-modem-sit/share/apn-overrides.conf` carries `[310/260:imsi=31026097]`
  so Google Fi SIMs resolve `h2g2` automatically without hijacking stock T-Mobile
  SIMs on `310/260`.
- When running with stock `cfg.db` carrier config (`[network] carrier_manifest`),
  Google Fi-TMO (`carrier_id=10014`) maps to manifest
  `1dc3731f311f87818dbf20fb24c264770b48c3d3` (`29` confseqs; stock `ShannonIms`
  `sim_configuration_310.xml` also sets `BLOCK_PDN_BY_INVALID_PCSCF=1`,
  `IMS_SINGLE_REGISTRATION_REQUIRED=0`, and `GEOLOCATION_PIDF_FOR_VOLTE_EMERGENCY_CALL=1`
  for Google Fi MVNO profiles).

## 4. Laguna AoC Voice Call Audio Targets (`voice_audio.py`)

Stock Laguna `mixer_paths.xml` exposes `65` AoC voice/incall ALSA controls for
wiring direct CP <-> AoC voice audio once Laguna amplifier protection and earpiece
gates match `omamobile-audio`:

- RX mixer path: `INCALL_RX Mixer EP1..7`
- TX mixer path: `EP1..6 TX Mixer INCALL_TX`
- AoC modem sync controls:
  - `AoC Modem Downlink ASRC Mode = ASP_ON`
  - `Voice PCM Stream Wait Time in MSec = 500`

Do **not** enable `[audio] card = auto` for `mustang` or `rango` in
`omamobile-modem-sit` until Laguna amplifier protection (`omamobile-speaker-protection`)
and top earpiece ceiling checks are verified on hardware.

## 5. Pixel 11 (`kodiak`) Scoping Boundary

Stock Tensor G6 (`malibu` / `kodiak`) replaces Samsung Shannon `S5400i` with a
MediaTek `a900a` modem stack (`mtkfusionrild`, `md_rfs`, `shared_modem_platform`,
MIPC/RFX IPC, and `com.android.imsstack`). `omamobile-modem-sit`'s Shannon RIL and
this `S5400i` plan apply to Pixel 10 (`mustang` / `rango`) only; `apn-overrides.conf`
carrier profiles remain reusable across both stacks.

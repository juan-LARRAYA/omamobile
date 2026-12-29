<!-- SPDX-License-Identifier: MIT -->
# Fingerprint plan (husky / zuma): the Pixel 8 Pro

Status (2026-12-05): **package support only, nothing run.** Blocked on the
panel LHBM in `panel_google_hk3`, which doesn't exist yet. That blocks
enrollment, so `omamobile-fingerprint` has no `allow_lhbm` line for hk3.
The kernel side so far is the disabled DT node from
omamobile/linux-omamobile#314 (on #313).

[V] = read from husky's vendor.img or from the phone. [I] = inferred,
mostly copied from the 9a (tegu), to be checked on the phone.

## The disabled DT node is not an RPMB gate

Once `omamobile-fingerprint` is installed and `/usr/lib/omamobile-fp/root`
exists (the extracted vendor root), the enabled `omamobile-fp.service` runs
at the next boot: preflight, then storageproxyd (which writes Trusty's
storage in the RPMB, and that can't be undone), then the TA load. The only
gate is the root being present. A disabled sensor node only stops the HAL
stage; it does not stop storageproxyd.

husky also has no modprobe.d file blacklisting `sg` and `goodix_fp` like
panther's and cheetah's (`omamobile-device-*/vendor/modprobe.d/omamobile-fingerprint.conf`).
Whether husky's kernel builds `goodix_fp` at all is unknown.

## What stock ships (vendor.img, CP4A.261105.040.A1, read with debugfs)

| Piece | Stock husky | Same as |
|---|---|---|
| Trusted app | [V] `/vendor/firmware/g7.app` (`ro.vendor.fingerprint.ta.name=g7.app`), sha256 `7c2ce06a…0619fe` | the 7 Pro's name |
| HAL | [V] `android.hardware.biometrics.fingerprint-service.goodix` (`g7_aidl_trusty`, fingerprint V3), sha256 `98ae47a6…0fa2a4` | the 9a's family |
| KeyMint | [V] `keymint-service.rust.trusty` (and `.citadel`); no C++ `keymint-service.trusty` | the 9a |
| Gatekeeper | [V] `gatekeeper-service.trusty` | all |
| storageproxyd | [V] `-d /dev/trusty-ipc-dev0 -r /dev/sg1 -p /data/vendor/ss -t ufs`, no `-f`/`-m` store maps (`init.zuma.rc`) | the 7 Pro: `MAP_STORES=0` |
| Sensor | [V] DT `goodix,g7-udfps` (optical UDFPS under the panel). [I] who owns the SPI bus is not read yet | |
| Panel | [V] `panel_google_hk3`, `exynos_drm.panel_name=google-hk3.20800a`, 1344x2992 | |
| Touchscreen | [V] `SALIXP Touchscreen` (read from the phone) | |

[V] Stock sets `persist.vendor.udfps.lhbm_controlled_in_hal_supported=true`
(the HAL lights the circle through Google's display HAL). Our props.conf
turns that off, as on every other phone: the bridge lights it through the
panel driver's `local_hbm_mode`.

## In the package

- `omamobile-fp-chroot`: `husky` case, found by `google,zuma-husky`.
- `props-husky.conf`: `ro.boot.hardware.platform=zuma`, `ro.hardware=husky`.
- `tools/extract-fingerprint-vendor -d husky`: the 9a's file list with g7.app.

Not verified on the phone, each [I]:

- `PANEL_NAME=google-hk3.20800a`: the bootloader's string as-is, as
  cheetah, panther, tegu and stallion use their cmdline `panel_name`. To be
  confirmed from a HAL log.
- the state line `On: 1344x2992@120`, `PANEL_HZ=120` and `LHBM_FIRST=1`:
  the 9a's, chosen because the HAL has the 9a's "Failed to parse refresh
  rate" string.

Each one can be overridden or fixed once the HAL is watched running.

## Still to do

1. Kernel: LHBM in `panel_google_hk3` (`local_hbm_mode`,
   `local_hbm_max_timeout`, `allow_lhbm`, the 7 Pro's guards). Then the
   modprobe line.
2. Kernel: the node enabled through an overlay, opt-in (the first start
   writes Trusty's storage in the RPMB; Derek wants storage opt-in,
   linux-omamobile#314).
3. On the phone, with the owner there, in this order:
   1. `systemctl mask omamobile-fp.service` **before** the root is pushed or
      extracted, so no boot can start storageproxyd.
   2. Extract the vendor root, run `check`.
   3. The stages before storage.
   4. Only at the opted-in storage step: `systemctl unmask
      omamobile-fp.service`. Storage writes the RPMB, which can't be undone.

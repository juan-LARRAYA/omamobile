<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-mustang

Omamobile system support package for the Google Pixel 10 Pro XL (`mustang`, Tensor G5 / `laguna`).

## Contents

- `/usr/lib/omamobile-device-mustang/laguna-graphics-start`, `omamobile-laguna-graphics.service`, `display-manager.service.d/10-omamobile-laguna.conf`, and `uwsm/env.d/20-omamobile-laguna-graphics`: pre-DM boot selection of KMS `AQ_DRM_DEVICES` and PowerVR Volcanic + Zink (strict ICD ELF/manifest validation with safe `llvmpipe` fallback) exported into the owner's `uwsm` user session (never running the compositor as root).
- `uwsm/env.d/20-omamobile-laguna-graphics` (`CHROMIUM_USER_FLAGS`): Arch Chromium ANGLE/GLES flags (`--use-gl=angle`, `--use-angle=gles`, `--disable-features=Vulkan,UseSkiaGraphite`, `--disable-gpu-rasterization`, `--ignore-gpu-blocklist`) exported into the owner session for Arch's launcher with no `/usr/local/bin` wrapper.
- `bin/omamobile-thermal-charger-guard` + `omamobile-thermal-charger-guard.service`: virtual skin telemetry, CPU/GPU frequency & backlight caps, MAX77779 JEITA/80%-bypass charging guard, USB-C overheat isolation, two-consecutive-reading `CRITICAL` shutdown confirmation, and a 60 s post-thermal-shutdown boot grace holding emergency limits instead of powering off immediately on boot.
- `bin/omamobile-wlan-mac`, `bin/omamobile-bt-coex`, `bin/omamobile-bt-addr`, `reboot-to`: bootloader DT/bootconfig WLAN/BT address provisioning, WLAN-before-BT coex sequencing, and reboot-reason helper.
- `vendor/udev/rules.d/10-omamobile-storage.rules`, `vendor/systemd/sleep.conf.d/10-omamobile.conf`, `vendor/systemd/system.conf.d/10-omamobile-reboot-watchdog.conf`, `vendor/systemd/network/20-usb-gadget.network`, `vendor/NetworkManager/conf.d/10-omamobile-usb.conf`, `/usr/lib/modules-load.d/laguna-mustang.conf`, `powervr-bind.service`: Arch-side UFS guard, s2idle-only sleep policy, 1-minute reboot watchdog, USB gadget networking, and PowerVR GPU bind helper.

Note: shared Laguna helpers (`laguna-graphics-start`, `omamobile-thermal-charger-guard`, `omamobile-bt-addr`, `omamobile-bt-coex`, `omamobile-wlan-mac`, `src/reboot-to.c`, `uwsm/env.d/20-omamobile-laguna-graphics`) are kept byte-identical with `omamobile-device-rango` so `tools/build-packages` can build each package directory standalone (verified by `cmp -s` in `test/all`).

Run `./test/all` for offline unit tests covering ICD fallback, `uwsm` env staging, `reboot-to` compilation, MAC/BD_ADDR provisioning, thermal/charger guard safety tiers + boot grace, and `install` staging.

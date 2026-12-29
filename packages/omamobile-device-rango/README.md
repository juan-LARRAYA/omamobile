<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-rango

Omamobile system support package for the Google Pixel 10 Pro Fold (`rango`, Tensor G5 / `laguna`).

## Contents

- `/usr/lib/omamobile-device-rango/laguna-graphics-start`, `/usr/lib/omamobile-device-rango/rango-lid-state`, `vendor/hypr/{device.lua,rango-monitors.lua}`, `omamobile-laguna-graphics.service`, `display-manager.service.d/10-omamobile-laguna.conf`, and `uwsm/env.d/20-omamobile-laguna-graphics`: dual-panel foldable session (`DSI-1` cover + `DSI-2` inner), Hall lid-state handoff, and pre-DM PowerVR Volcanic + Zink / `llvmpipe` env selection exported into the owner's `uwsm` session (never running as root).
- `uwsm/env.d/20-omamobile-laguna-graphics` (`CHROMIUM_USER_FLAGS`): Arch Chromium ANGLE/GLES flags (`--use-gl=angle`, `--use-angle=gles`, `--disable-features=Vulkan,UseSkiaGraphite`, `--disable-gpu-rasterization`, `--ignore-gpu-blocklist`) exported into the owner session for Arch's launcher with no `/usr/local/bin` wrapper.
- `bin/omamobile-thermal-charger-guard` + `omamobile-thermal-charger-guard.service`: virtual skin telemetry, CPU/GPU frequency & backlight caps, MAX77779 JEITA/80%-bypass charging guard, USB-C overheat isolation, two-consecutive-reading `CRITICAL` shutdown confirmation, and a 60 s post-thermal-shutdown boot grace holding emergency limits instead of powering off immediately on boot.
- `bin/omamobile-wlan-mac`, `bin/omamobile-bt-coex`, `bin/omamobile-bt-addr`, `reboot-to`: bootloader DT/bootconfig WLAN/BT address provisioning, WLAN-before-BT coex sequencing, and reboot-reason helper.
- `vendor/modprobe.d/omamobile-rango-modem.conf`, `vendor/omamobile/modem-sit.conf.d/50-rango.conf`, `vendor/systemd/system/omamobile-{sitd,sit-data}.service.d/`: the modem and SIT policy. The modem starts only by hand (`systemctl start omamobile-modem`), its drivers never load at boot, SIT needs a modem that is already ONLINE, and calls get no audio route.
- `vendor/udev/rules.d/10-omamobile-storage.rules` (`sd[a-e]` whole-disk LUNs + `sd[a-e][0-9]*` excluding `userdata`, covering zoned LUN 4 `sde`), `vendor/systemd/sleep.conf.d/10-omamobile.conf`, `vendor/systemd/system.conf.d/10-omamobile-reboot-watchdog.conf`, `vendor/systemd/network/20-usb-gadget.network`, `vendor/NetworkManager/conf.d/10-omamobile-usb.conf`, `/usr/lib/modules-load.d/laguna-rango.conf`, `powervr-bind.service`: Arch-side UFS guard, s2idle-only sleep policy, 1-minute reboot watchdog, USB gadget networking, and PowerVR GPU/PM helpers.

Without `#1459`'s opt-in `OMAMOBILE_MONITOR_HANDOFF=1` support in Hyprland, `rango-monitors.lua` still selects cover vs inner at boot via `rango-lid-state` and disables the outgoing DSI panel before enabling the incoming one on fold/unfold (meeting `dc9x00`'s `active_mask == 0` constraint, with a brief 0-output rebuild instead of seamless handoff); with `#1459` merged, `OMAMOBILE_MONITOR_HANDOFF=1` enables seamless handoff cleanly.

Shared Laguna helpers (`laguna-graphics-start`, `omamobile-thermal-charger-guard`, `omamobile-bt-addr`, `omamobile-bt-coex`, `omamobile-wlan-mac`, `src/reboot-to.c`, `uwsm/env.d/20-omamobile-laguna-graphics`) are kept byte-identical with `omamobile-device-mustang` so `tools/build-packages` can build each package directory standalone (verified by `cmp -s` in `test/all`).

Run `./test/all` for offline unit tests covering dual-panel config staging, ICD fallback, `uwsm` env staging, `reboot-to` compilation, MAC/BD_ADDR provisioning, thermal/charger guard safety tiers + boot grace, `cmp -s` parity with `omamobile-device-mustang`, and `install` staging.

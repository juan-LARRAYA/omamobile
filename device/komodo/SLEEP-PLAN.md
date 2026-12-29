<!-- SPDX-License-Identifier: MIT -->
# Pixel 9 Pro XL (komodo) power checks

Status as of 2026-12-15 on one development phone running
`7.3.0-rc6-omamobile-komodo+`. These are opt-in bring-up checks. Nothing here
is installed by a package or requests a system suspend. A development port
with a working display and a local recovery path is required.

## P0. Baseline (read only)

From `device/komodo/bringup` run `python3 -B test-power.py` on the host.
On the phone, check `python3 blank-idle.py` and `iw dev wlp1s0 get power_save`.
Record both settings. Skip a trial if the device, driver or interface does
not match, or another service manages the setting. Keep brightness, network,
workload and charge state fixed. Change one setting at a time.

## P1. Blank screen with the SoC awake (display risk)

Start with a working lock and wake path and the screen on. Only try this if
P0 reported `screen_off=0`. Run `sudo python3 blank-idle.py --seconds 60`.
After the confirmation, blank the display normally, then wake it within
the minute. Mode 1 stops repeated black frames after the next DPMS off.
It leaves panel sleep (mode 2) alone. This is separate from suppressing
identical frames on a lit screen.

Expect normal blanking followed by a responsive display and fresh frames.
Stop on a stale display, timeout or flicker. Ctrl-C or expiry restores 0
if the setting is still 1. Check P0 again. If the process was killed and
the original 0 was lost, restore it with
`echo 0 | sudo tee /sys/module/gs_decon/parameters/screen_off`.
Changes apply on a DPMS transition. A parameter write alone cannot recover
a stuck panel: reboot with `systemctl reboot`.

Earlier paired 24 s windows, modem online and Wi-Fi connected, gave
475 → 394 mA and 468 → 346 mA at the battery (mode 0 → 1). A separate
60 s mode 1 sample averaged 345 mA. The original service set the mode
for those measurements. The bounded helper still needs an on-device run.

## P2. Wi-Fi during use (connectivity risk)

Use a local console. Confirm that the internal interface is `wlp1s0`,
the active profile uses the default power-save policy, and no file of
this name already exists in `/etc/NetworkManager/conf.d/`. Copy only
[zz-komodo-wifi-powersave.conf](bringup/zz-komodo-wifi-powersave.conf)
there as root, mode 0644. Run `sudo nmcli general reload conf` and
reconnect locally. Expect `iw dev wlp1s0 get power_save` to report on.
Check latency, packet loss, throughput and touch scrolling. Stop on
disconnects or regressions. To revert, remove just the added file,
reload the configuration, reconnect and compare with P0.

Two pairs in opposite order on a synthetic feed (88 s per condition,
60 Hz, both with the lens fix) averaged 612.1 mA off and 556.0 mA on.
All 1,920 scroll frames per condition met their deadlines. Mean p95
render time was 7.53 and 7.54 ms respectively. One transition interval
exceeded 25 ms with power save on. Real touch latency remains untested.

## P3. Check idle autofocus supplies (read only)

With cameras closed and runtime PM settled, run `sudo python3 lens-idle.py`
before and after an independently validated sleep cycle, and after each
camera has streamed and closed. This requires two bound AK7375 actuators,
runtime PM debug attributes and the kernel regulator summary in debugfs.
Exit 0 means all four per-consumer enable counts are zero. Stop on exit 1
(a retained vote) or 2 (inconclusive). The check changes no PM state.

Both idle lenses previously held one vote each on vdd and vio after resume.
Releasing those votes dropped the camera rail from 190.8 to 1.9 mW with
the display blank (16 s windows). With runtime PM force helpers for
system sleep ([linux-omamobile#426](https://github.com/omamobile/linux-omamobile/pull/426)), all four counts stayed at zero on resume and returned to
zero after streaming. Rail measurements overlap battery measurements.

## System sleep remains experimental

A separate development kernel and suspend harness confirmed SoC and
memory power-down in nine complete cycles. Charge divided by 158.27 s
inside sleep gave 65.21 mA. One interrupted trial was excluded. This
excludes wake time and network recovery. Wi-Fi and mobile data were
interrupted and restored after wake. Resume still reported a UFS lane
calibration warning. Keep automatic suspend disabled pending storage,
radio reachability and repeated wake validation.

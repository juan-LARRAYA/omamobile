<!-- SPDX-License-Identifier: MIT -->
# Pixel 9 Pro XL (Komodo) wired power checks

This optional tool reads sysfs on a development phone. It needs Python 3.9+
and the MAX77779 power supplies. It installs nothing, sends no USB requests
and does not touch I2C, charger settings, USB roles or sleep policy.

## W0. Check the reader offline

From `device/komodo/bringup`, run `python3 -B test-wired-power.py` on the host.
Fixtures cover a missing USB Type-C port manager (TCPM), several advertised
states, changing limits, missing readings and a simulated one-minute window.

## W1. Identify the baseline

On the phone with a known wired power source and no wireless pad, run
`python3 -B wired-power.py`. Keep the network, screen, workload, battery
level and temperature comparable between runs. Do not assume that a cable
carrying power also has a working data path.

- `online` and `status` are the charger's online flag and battery status.
  An offline charger can still report non-zero settings.
- `no-tcpm` means no matching TCPM supply was visible. It says nothing about
  the actual bus voltage. Even with TCPM, the ordinary 5 V state can reflect
  either Type-C power or a PD contract. A reported 9 V is a software value.
- `tcpm_uv` and `tcpm_limit_ua` come from TCPM voltage_now and current_now.
  These are the selected voltage and current limit. The charger's
  `input_limit_ua` and `charge_setting_ua` are also settings. Measuring
  power at the port requires an external meter.
- `5V-limit-unreported` means TCPM reports online at 5 V with a zero limit.
  This can happen at default USB current without a controller callback.
  The tool leaves `tcpm_limit_ua` null and can still estimate battery power.
  A missing limit file or a zero limit in another mode invalidates the window.
- `udc` reports the USB device controller state when unambiguous. It can be
  stale after a replug. Check enumeration on the host separately.

## W2. Compare net battery power

With stable charging, run `python3 -B wired-power.py --measure`. It samples
13 times about five seconds apart. The result includes the first and last
readings, elapsed seconds and a quality flag. A missing or changing port,
a charging interruption, an inconsistent sample or a long gap can invalidate
the window. A consistently absent TCPM still allows a battery-only estimate.

When `quality` is `battery-only`, `mean_battery_w` is the time-weighted mean
of battery current_avg (µA) times voltage_now (µV), divided by 10¹².
The gauge averages current internally. A negative value means a net loss.
The temperature field `temp` is in tenths of a degree Celsius and
`peak_temp_c` is the highest sampled battery temperature in °C.

Changes between samples can be missed. The phone's workload and conversion
losses affect the result. Use matched windows and record the source and
conditions separately. The tool cannot verify fast charging by itself.

<!-- SPDX-License-Identifier: MIT -->
# Suspend plan (cusco / SM6450)

Status (2026-12-25): **s2idle works, from RAM**: the phone sleeps and wakes on Power, 6
times out of 6. Deep sleep is not tested.

Goal: the phone sleeps and wakes on Power.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The firmware offers `deep`, and Linux picks it by default: `/sys/power/mem_sleep`
  read `s2idle [deep]`. So `echo mem > /sys/power/state` would go to a sleep nobody has
  tested here. Boot with `mem_sleep_default=s2idle`.
- [V] The Power key and the RTC alarm wake the phone from s2idle. Each showed up as the
  wake interrupt, `pmic_pwrkey` and `pm8xxx_rtc_alarm`.
- [V] The RTC is in the PMK8350 and needs a device tree node. Its clock cannot be set, so
  it counts from its own zero; the alarm works anyway.
- [V] USB goes away while the phone sleeps and comes back by itself.

## Runbook

1. Boot from RAM a kernel without storage drivers, with `PM_DEBUG`, `PM_SLEEP_DEBUG` and
   `RTC_DRV_PM8XXX`, and `mem_sleep_default=s2idle no_console_suspend`.
2. Check that `/sys/power/mem_sleep` reads `[s2idle] deep`. If not, stop.
3. Rehearse with `/sys/power/pm_test`: `freezer`, `devices`, `platform`. Each returns by
   itself after 5 s. Then write `none`.
4. Sleep with an alarm: `echo +12 > /sys/class/rtc/rtc0/wakealarm`, then
   `echo freeze > /sys/power/state`. USB drops, so run it detached and log to RAM.
5. Repeat, waking with a short press of Power. Set an alarm of 200 s as a fallback.
6. Load the display, touch, the ADSP, the battery and the Type-C port, and repeat 4 and 5.
7. After each one read `/sys/power/pm_wakeup_irq` and `/sys/power/suspend_stats/`.

If it does not wake: hold Power and Volume down for 10 to 15 s to reach fastboot.

## Results

| Loaded | Wake | Result |
| --- | --- | --- |
| basics: USB, keys, RTC | rehearsals | 3 of 3 |
| basics | alarm | 3 of 3 |
| basics | Power | 3 of 3 |
| display, touch, ADSP, battery, Type-C | alarm, screen on | 3 of 3 |
| the same | alarm, screen blanked first | 3 of 3 |
| the same | Power | 3 of 3 |

- [V] 18 passes, no failure. The longest sleep was 95 s.
- [V] After the last three the picture was normal to the eye and touch gave events.
- [V] The first sleep after blanking the screen logged `enc35 timeout pending` once, from
  the display driver. The screen came back. The cause is not known.
- [V] After sleeping with the screen blanked, it wakes with the screen on.

## Open questions

- [V] The counters for the SoC, CX and DDR sleep stay at 0, so the phone does not reach
  its deep states. [I] CX stays on because the deeper CPU group state is left out
  ([plan](POWER-PLAN.md)).
- Not tested: deep sleep, the drain while asleep, sleeps longer than 95 s, the GPU in
  use, UFS, Wi-Fi, Bluetooth, the Omamobile session, and moving the cable while asleep.

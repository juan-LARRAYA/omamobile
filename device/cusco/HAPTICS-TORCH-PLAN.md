<!-- SPDX-License-Identifier: MIT -->
# Haptics and torch plan (cusco / SM6450, PM7250B and PM6150L)

Status (2026-12-25): **done, from RAM**: feedbackd buzzes and the torch tile of the
Omamobile desktop turns the torch on and off.

Goal: feedbackd buzzes and the torch tile lights the rear LEDs.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The motor hangs from the vibrator block of the PM7250B, at `0x5300` in SPMI
  address 9. Mainline drives it with `pm8xxx-vibrator`, as `qcom,pmi632-vib`.
- [V] **Stock drives the motor with 2.9 V, with overdrive off. The mainline driver
  goes up to 3.5 V at full strength.** It had no way to set a lower limit.
- [V] The torch is on channels 1 and 2 of the flash block of the PM6150L, at
  `0xd300` in SPMI address 5. Mainline drives it with `leds-qcom-flash`.
- [V] Stock sets 300 mA in each torch channel, with a maximum of 500 mA.

## Design

- A new property, `qcom,vib-max-microvolt`, caps the voltage in the kernel, so no
  program can go over 2.9 V.
- The torch is one LED, `white:torch`, with 300 mA in total: half of stock. The
  driver also sets the hardware clamp of the block from that limit.
- The camera flash is not described: it is not needed here and was not tested.

## Runbook

1. Boot from RAM and load `pm8xxx-vibrator` and `leds-qcom-flash`. Nothing may
   vibrate or light up yet.
2. Three pulses of 200 ms, from weak to full strength.
3. The torch at 10, 30, 75 and 150 mA, two seconds each. Do not look into it.
4. `fbcli -E phone-incoming-call`, and `brightnessctl -d white:torch set 100%`,
   then `set 0`.

## Results

- [V] The owner felt the pulses and saw the torch light up.
- [V] feedbackd 0.8.9 finds the motor with its own udev rule. The owner felt a call
  and a message alert.
- [V] `white:torch` is the name that the shell's tile looks for. The owner
  pressed it in the desktop, running from RAM: on, and off two seconds later.
- [V] In that desktop D-Bus started feedbackd as the user, and it opened the motor.
  The owner felt a call and a message alert there too.

## Open questions

- The tile needs a udev rule that lets the `video` group write the brightness, as
  the r8q package has. The test added it by hand; a device package must ship it.
- The torch was on for a few seconds at a time. Its temperature over minutes, and the
  brightness against stock, are not measured.
- Whether each of the two channels has an LED of its own.

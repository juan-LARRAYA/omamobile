<!-- SPDX-License-Identifier: MIT -->
# Sensors plan (cusco / SM6450)

Status (2026-12-25): **all five sensors answer and the screen rotates by itself, from
RAM**.

Goal: services online, auto-rotate.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The sensors belong to the ADSP: an icm4x6xx accelerometer and gyroscope, a qmc630x
  compass, and an stk3acx for light and proximity.
- [V] The ADSP asks a user space server for its settings, over FastRPC. `hexagonrpcd -s`
  on `/dev/fastrpc-adsp-secure` serves them, and `ssccli` reads the sensors. This is the
  recipe of the dodge port.
- [V] FastRPC uses the SMMU streams `0x1803` to `0x1805`.
- [V] The settings are the sensor registry in `persist` and the vendor's sensor
  configuration. Both come from the phone and stay off the repository.
- [V] The files are served read only. The ADSP tries to write `temp.json` and is refused,
  and the sensors work anyway.
- [V] `hexagonrpcd` has to start within seconds of the ADSP. Almost two minutes later the
  sensors never appeared: `Unable to initialize`.
- [V] Auto-rotate is the dodge service with the same matrix: -x, -y, z.

## Runbook

1. Boot from RAM a kernel without storage drivers.
2. Put the registry and the configuration, copied earlier, in one directory in RAM.
3. Start the ADSP and, right after it, `hexagonrpcd -f /dev/fastrpc-adsp-secure -d adsp -s
   -R <directory>`.
4. Read each sensor with `ssccli`.
5. Start the desktop, then the auto-rotate service. It has to wait for Hyprland, or it
   starts without `HYPRLAND_INSTANCE_SIGNATURE` and never rotates.
6. Turn the phone by hand and touch the corners while it is sideways.

## Results

- [V] Accelerometer, gyroscope, compass, light and proximity all give readings.
- [V] The screen follows the phone, and touch stays right while it is sideways.

## Open questions

- Not tested: automatic brightness, the screen going off near the ear, the calibration of
  the compass, and the sensors after a sleep.
- Nothing is packaged: an installed phone still needs services for these steps, and a
  read-only way to reach the registry in `persist`.

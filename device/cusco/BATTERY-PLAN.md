<!-- SPDX-License-Identifier: MIT -->
# Battery plan (cusco / SM6450, PM7250B through the ADSP)

Status (2026-12-25): **Linux reads the battery through the ADSP**, from RAM.
The USB link drops when the ADSP starts, and a script brings it back for now.
The owner allowed two steps: start the ADSP with its stock firmware to read the
battery, and let UCSI reset the Type-C port.

Goal: level, voltage, current, temperature and charging state in
`/sys/class/power_supply`. Charge control is not part of this plan.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] Stock disables the PM7250B gauge and charger nodes. Android reads them
  from the ADSP, over the `PMIC_RTR_ADSP_APPS` channel of `pmic_glink`.
- [V] The ADSP's loader is at `0x03000000`, its memory at `0x87300000`, 33 MiB.
  Stock votes `cx` and `mx` at level 384 for it.
- [V] Its firmware is signed and comes from the phone's stock firmware. It is
  not in this repository and must not be published.
- [V] **A fuse picks the firmware.** `adsp_variant` is at byte `0x117` of the
  QFPROM, bits 2 to 7. It reads 4 on this phone, and stock then loads
  `adsp2.mdt` instead of `adsp.mdt`. Read it before you load either one.
- [V] `qcom_battmgr` works with the SM8350 variant of its messages, which has
  no writable property.
- [V] Without a vote from Linux on `cx` and `mx`, the ADSP starts. [I] The
  bootloader leaves them high enough. `rpmhpd` is left out for now: before its
  sync state it votes the highest level, and after it drops what nobody asks
  for, such as the display.

## Design

- `qcom_q6v5_pas` starts the ADSP; GLINK over SMEM carries `pmic_glink`;
  `qcom_battmgr` exposes the battery and `ucsi_glink` the Type-C port. All are
  mainline drivers.
- The device tree adds the IPCC, SMP2P, the ADSP and the `pmic-glink` node.
- One change per boot: the mailbox first, then the ADSP, then the battery.

## Risks

- **The ADSP takes over charging**, as it does under Android. Linux must not
  write any charge limit, current or voltage.
- The phone may hang or restart. USB may drop, and the USB shell with it.
- A wrong memory region ends in a hypervisor fault and a restart.

## Runbook

1. Note level, voltage and temperature in Android.
2. Boot from RAM, without storage drivers and without the ADSP. Check that the
   mailbox and SMP2P load with no error.
3. Start the ADSP. Watch the log and the temperature for ten minutes.
4. Load `pmic_glink` and `qcom_battmgr`. Only read.
5. Stop and return to Android if the battery passes 45 C, the readings make no
   sense, or the ADSP restarts.

Gate: level within 3 points, voltage within 100 mV and temperature within 3 C
of Android's values, taken a few minutes apart.

## Results

Five readings in 24 seconds, on a charger, two minutes after Android:

| Value | Linux | Android |
| --- | --- | --- |
| Level | 100 % | 100 % |
| Voltage | 4477 mV | 4408 mV |
| Current | 480 to 498 mA | 493 mA |
| Temperature | 35.0 C | 35.0 C |

The gate passes, at a full battery only. A second run read the battery every
30 seconds for ten and a half minutes: the ADSP stayed up at 35.0 C, and the
state went from `Charging` to `Full` with 0 mA. The ADSP ends the charge on its
own.

### Unplugging the cable

The owner allowed UCSI, which resets the Type-C port through the ADSP. With it,
and `power/control` of `a600000.usb` set to `auto`, unplugging the cable
suspends the USB block and plugging it in brings it back, with no script. The
drop when the ADSP starts still needs one: set the USB role to `none` and then
to `device`.
Unplugged, the battery reported `Discharging` at about 449 mA, from 4453 to
4422 mV in 3 min 20 s at 34.0 C, and `Charging` after.

## Open questions

- `qrtr` logs `failed to announce new service` once when the ADSP starts. The
  battery works in spite of it.
- [V] USB drops about half a second after the ADSP starts. [I] It resets the
  Type-C port. `soft_connect` alone does not bring it back; the role change
  above does, and so does suspending `dwc3` while disconnected. The boot has to
  do it without a script. Do not unbind `dwc3-qcom` in that state: it hung.
- Readings below 94 %, and USB host mode.

<!-- SPDX-License-Identifier: MIT -->
# USB-C and charging plan (cusco / SM6450)

Status (2026-12-25): **testing, from RAM**: a 5 V charge ends by itself at 100 %, and
replug works 5 times out of 5. Fast charging, the host role and charging with a hot or
cold battery are not tested.

Goal: replug works and the phone charges safely.

[V] = read from the phone or from source. [I] = inference, still to check.

## Who controls the charge

- [V] The ADSP firmware runs the charger, on Linux as on stock Android. Linux only
  reads it, through `qcom_battmgr`, and reads the port through UCSI. Nothing here
  writes to the charger.
- [V] The stock kernel driver sends the ADSP fixed limits, 4.50 V and 4 A in the log of
  this phone. Its device tree has no temperature bands. That driver stops the charge at
  60 C by default ([source](https://github.com/MotorolaMobilityLLC/motorola-kernel-modules/tree/MMI-U2UU34.40-24-7/drivers/power)).
- [V] The ADSP firmware contains code for temperature bands (JEITA). [I] It protects the
  battery on Linux too. This was not seen working: the battery did not pass 37 C while
  charging.
- [V] On Linux there is no second cutoff like the 60 C one of stock.

## Why there is no temperature guard in Linux

The Pixels need one because Linux programs their charger. Here the ADSP does. The notes
of the other two ports that use `qcom_battmgr`, dodge and muyu, describe no Linux guard
either.

The stock driver has a message to stop the charge. It was never sent from Linux, and how
to recover if the charge stays stopped is not known, so it is left out. Until the
bands of the ADSP are seen working, do not leave the phone charging unattended or in a
hot place.

## Runbook

1. Boot from RAM and start the ADSP ([battery plan](BATTERY-PLAN.md)).
2. Every 3 to 5 s, log `status`, `capacity`, `voltage_now`, `current_now` and `temp` of
   `qcom-battmgr-bat`, and `online` of `qcom-battmgr-usb`. Only read.
3. Charge to 100 % and wait for `Full`.
4. Take the cable out, discharge, plug it in again and log the charge.
5. Replug 5 times, turning the connector each time. Watch the port on the computer too.

Stop: take the cable out if the battery reaches 45 C or passes 4.50 V.

## Results

All on the USB port of a computer, at 5 V.

| Test | Result |
| --- | --- |
| Charge from 98 % to the end | the current falls from 1627 to 445 mA, then `Full` and 0 mA; at most 4.484 V and 35 C. Stock ends at 450 mA |
| Charge from 74 to 85 % | 14 minutes, at most 2.26 A and 4.357 V; the battery cools from 37 to 35 C |
| Replug | 5 of 5: USB comes back on the computer, and the phone charges again within 4 s, at about 1.8 A |

- [V] For a moment after each change of the cable, `status` reads `Not charging` and the
  current is the one from before. Wait a few seconds before trusting them.
- [V] sysfs has no `orientation` for the port, so the side of the connector was not
  recorded.

## Not tested

- Fast charging: stock allows up to 68 W; there was no wall charger.
- The host role: there was no USB-C accessory or adapter. The port reports both roles.
- Charging with a hot or a cold battery.
- Charging while the phone sleeps.

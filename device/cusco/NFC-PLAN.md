<!-- SPDX-License-Identifier: MIT -->
# NFC plan (cusco / SM6450)

Status (2026-12-26): **the controller finds a card, from RAM**.

Goal: detect a tag.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] An ST controller at address `0x08` on the I2C bus at `0xa80000`. It speaks plain
  NCI 2.0, so `st-nci` drives it as `st,st54j-i2c`.
- [V] Interrupt on GPIO 9, active high. Reset on GPIO 6, clock request on GPIO 7.
- [V] The stock bus speed, 1 MHz, gives bus errors here. 400 kHz is clean.
- [V] The controller rejects RF discovery until NFC mode is on. ST's public HAL turns it on
  every time it opens the chip, and the driver now does the same.
- [V] The notification of the hardware reset arrives late, and the NCI core took it for the
  answer to its own reset. The driver drops it.

## Do not

- Do not send the settings of the vendor's `st21nfc_conf` files, and do not load its
  firmware file. Both are written to the chip for good.
- Do not scan the bus with `i2cdetect`, and do not turn on the secure element.

## Runbook

1. Boot from RAM a kernel without storage drivers.
2. Load `st-nci_i2c`. `/sys/class/nfc/nfc0` appears.
3. Turn NFC on, poll, and hold a card against the back of the phone.

## Results

- [V] Nine detections of one contactless card, on the work branch.
- [V] On the cleaned-up kernel it turns on, polls and turns off without errors, twice. The
  card was not tried again on that build.

## Open questions

- Not tested: reading the contents of a tag, card emulation, NFC after a sleep, and its power
  draw.
- The driver change also runs on the Pixel 7 Pro, which uses the same driver in the same mode.
  It was only tested here.

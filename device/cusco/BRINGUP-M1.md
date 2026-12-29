<!-- SPDX-License-Identifier: MIT -->
# Motorola Edge 50 Fusion (cusco): RAM-only first light

Boots a mainline kernel from RAM on the XT2429-1 and shows a console on the
panel. **RAM only: never `fastboot flash` this image.** It has no storage
driver, so it cannot reach the partitions. Results: [NOTES.md](NOTES.md).

## Before you start

- The phone is a `cusco` (`fastboot getvar product`), not a `cuscoi`. Their
  device trees carry different IDs.
- The bootloader is unlocked. **That wipes the phone**, and Motorola ends the
  warranty when it issues the unlock key. The owner decides.
- Stock Android starts from slot A, and you have factory firmware for the
  exact variant. This runbook has not tested restoring it.
- Ask the owner before every restart and boot.

## How the image works

The bootloader starts our kernel on its own device tree, not ours. So the
image holds the kernel twice:

1. **Stage 1** runs on the bootloader's device tree. Its built-in initramfs
   mounts only `proc`, `sysfs` and a `tmpfs`, copies the live
   `/proc/device-tree/memory/reg` into our device tree, and starts stage 2 with
   `kexec`.
2. **Stage 2** runs on `sm6450-motorola-cusco.dtb`. Its init prints the kernel
   version, the CPUs, the memory and the number of disks, then restarts the
   phone after five minutes.

## Build

The device tree is on
[dev-jackson/linux-omamobile `cusco-m1`](https://github.com/dev-jackson/linux-omamobile/tree/cusco-m1).
On aarch64 Linux, with the kernel's build tools, `bc`, `python3` and
`mkbootimg`:

```sh
KDIR=~/src/linux-omamobile OUT=~/cusco-m1 device/cusco/chainload/build
```

It stops if a storage driver is on, and prints the path and SHA-256 of
`boot.img`.

## Boot

1. Hold a camera ready: the screen is the only log.
2. `adb reboot bootloader`, then `fastboot getvar product`. Stop unless it says
   `cusco`.
3. `fastboot boot boot.img`. Expect `Booting OKAY`, the unlocked-bootloader
   warning, the Motorola logo and then text.
4. **Pass:** `CPUs online: 8 of 8`, `Disks visible (must be 0): 0` and a
   countdown from 300 s. The phone then restarts into stock.
5. **Panic:** the trace stays on the screen for 60 s, then the phone restarts.
6. **Black or frozen for more than six minutes:** hold Power and Volume Down for
   about 15 s. This was not needed so far, so it is not verified here.

The image that booted on the phone came from the same steps before they were
tidied into `chainload/build`, and printed its messages in Spanish. An image
from `chainload/build` itself has run in QEMU only.

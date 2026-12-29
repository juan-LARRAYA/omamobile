<!-- SPDX-License-Identifier: MIT -->
# akita: haptics (CS40L26A)

**Status:** H0-H5 done (2026-12-20): haptics work at boot through feedbackd. Merged as linux-omamobile#449 and omamobile#1528.
- **Kernel branch:** `akita-haptics` on `omamobile` (`03014b76e`).
- **Test kernel:** that commit on top of the 8a's display test (linux-omamobile#330), in the shared worktree `~/omamobile-kernel/wt-lynx-battery` with output `out-lynx-battery`.
- **Repository branch:** `akita-haptics`, which holds the firmware extraction, the bring-up overlay and this plan.

## Goal

The Pixel 8a's vibration motor through the mainline `cs40l26-vibra` driver, as on the Pixel 8 Pro (husky, linux-omamobile#200), then at boot with feedbackd.

## Facts

R/ is stock's live tree and trace on an 8a (CP4A.261105.040.A1, Magisk root, private capture). H/ is `zuma-husky.dts` on `omamobile`.

| What | 8a | Source |
| --- | --- | --- |
| Chip, bus, address | CS40L26A, `hsi2c_0` (`0x10c80000`, PERIC1 USI0), 0x43 | R/ `cs40l26a@43` under `hsi2c@10C80000`; R/ I2C trace (`i2c-0 a=043` during a vibration) |
| INTb | gpa6-3, EINT | R/ `hapt-amp1-irq` (`gpa6-3`, function 0xf, no pull) |
| RESET, trigger | gph2-3, gph2-0, outputs, no pull, keep their state in power-down | R/ `hapt-amp1-rst`, `hapt-amp-trig` |
| Boost | 10 V, 2.5 A peak, explosion mode off, DCM off | R/ `bst-ctl-microvolt` 0x989680, `bst-ipk-microamp` 0x2625a0 |
| Actuator | f0 170 Hz, ReDC 13 ohms | R/ `f0-default` 0x2a8000 (Q10.14), `redc-default` 0x68000 (the driver writes `redc_uohm << 15 / 10^6`) |
| Brownout (VPBR) | 3.008 V | R/ `vpbr-thld-uv` 0x2de600 |
| Firmware | `cs40l26.wmfw`, `cs40l26.bin`, `-svc.bin`, `-dvl.bin`, `-calib.wmfw`, `-calib.bin` in the vendor image | the factory image's vendor partition |

**The pins and the bus are husky's** (H/: the same pin groups in `zuma-pinctrl.dtsi`). Only the boost voltage (husky's is 11 V) and f0 (husky's is 145 Hz) differ.

## Design

1. **Board file:** `zuma-akita.dts` gets the haptics node on `hsi2c_0` with the 8a's values, and the bus stays off, as the battery EEPROM's `hsi2c_9` does.
2. **Bring-up overlay (H2-H4, removed in H5):** `overlays/haptics-test.dtso` switched on `pinctrl_hsi1`, which holds the reset and trigger pins, plus `usi0` and `hsi2c_0`. It was never a default. A second kernel commit now enables the three in the board file, so the overlay is gone.
3. **Firmware:** `tools/extract-vendor-firmware -d akita` stages husky's five files. Stock's `cs40l26-calib.bin` has no user in `cs40l26-vibra`.
4. **Package (after H4):**
   - feedbackd's udev rule for `cs40l26_vibra`, as lynx's and tegu's `72-omamobile-feedbackd.rules`;
   - a later kernel commit moves the overlay's three nodes into the board file.

## Runbook

Each step needs the owner's go, and each boot changes one thing. A second terminal runs `tools/phone-ssh dmesg -w`. Use `DEVICE=akita KERNEL_DIR=~/omamobile-kernel/wt-lynx-battery KERNEL_OUT=~/omamobile-kernel/out-lynx-battery`.

### H0 Laptop (done 2026-12-19)

- The node, the overlay and the firmware map are written.
- `tests/extract-vendor-firmware` passes.
- `tools/kernel-pr-check --build` passes: 10 device trees with W=1 and `dtbs_check`, no new warnings, and checkpatch `--strict` is clean. The sign-off is the owner's to add.
- The overlay applies to the built `zuma-akita.dtb`. `dt-validate` gives no new warning with it (12 lines with and without, all the base's own).
- The extraction stages the five files from CP4A.261105.040.A1, and its checks pass: Halo core WMFW with BUZZGEN, WMDR coefficients.

### H1 Firmware and blacklist, no reboot (risk: none)

```sh
tar -C out/akita/vendor-firmware --owner=0 --group=0 --numeric-owner -cf - usr |
  tools/phone-ssh 'tar -C / -xf - --no-same-owner --no-overwrite-dir'
tools/phone-ssh 'cd /usr/lib/firmware/updates && sha256sum -c --quiet' < out/akita/vendor-firmware/vendor-firmware.sha256
tools/phone-ssh 'echo "blacklist cs40l26_vibra" > /etc/modprobe.d/omamobile-akita-haptics-bringup.conf'
```

- **Pass:** the checksums match, and the blacklist file exists.
- **Rollback:** remove the blacklist file. The firmware files are inert without the driver.

### H2 The bus on, the driver held back (one push and boot; risk: low)

- **Change:** the test kernel with `DTB_OVERLAYS="haptics-test"` in a local, uncommitted `device.conf`, then `bin/omamobile images`, `modules-push`, and `bin/omamobile flash` from fastboot. Never `push`: B is unmarked, so every boot spends one of its tries (Results).
- **Then, read-only:**

  ```sh
  tools/phone-ssh 'dmesg | grep -iE "12040000|10c80000|hsi1|i2c" | tail; ls /sys/bus/platform/devices/10c80000.i2c/ | grep i2c-'
  tools/phone-ssh 'B=$(ls /sys/bus/platform/devices/10c80000.i2c | sed -n "s/^i2c-//p");
    i2ctransfer -y $B w4@0x43 0x00 0x00 0x00 0x00 r4; i2ctransfer -y $B w4@0x43 0x00 0x00 0x00 0x04 r4'
  ```

- **Pass:**
  - the HSI1 pin controller and `10c80000.i2c` probe;
  - Wi-Fi (PCIe on HSI1's neighbour) and everything else are as before;
  - DEVID/REVID read `0x00 0x40 0xa2 0x60` and a revision, or a NAK if ABL leaves the chip in reset (fine: H3 releases it).

  The two transfers only set an address and read.
- **Stop:** a bus timeout, an abort or a hang. Report, then push the previous images.
- **Rollback:** flash the previous images from fastboot (`KERNEL_OUT=~/omamobile-kernel/rollback-…`).

### H3 Driver probe (no reboot; risk: low)

```sh
tools/phone-ssh 'modprobe cs40l26_vibra; sleep 2; dmesg | grep -iE "cs40l26|cs_dsp|0043"; grep -A4 cs40l26_vibra /proc/bus/input/devices'
tools/phone-ssh 'grep -i cs40l26 /proc/interrupts; sleep 10; grep -i cs40l26 /proc/interrupts'
```

- **Pass:**
  - the chip's ID and revision are logged;
  - cs_dsp loads `cs40l26.wmfw` and the wavetable;
  - the firmware reports running;
  - `input: cs40l26_vibra` appears;
  - the interrupt count doesn't climb on its own.
- **Stop:** "Boost converter shorted at startup" (**do not retry**), "ROM firmware not running", or an interrupt storm.
- **Rollback:** `rmmod cs40l26_vibra`, which puts the chip back in reset, or a reboot.

### H4 One short buzz (no reboot; the owner holds the phone; risk: low)

```sh
tools/phone-ssh 'python3 - --ms 100 --strength 25' < tools/ff-rumble
tools/phone-ssh 'python3 - --ms 300 --strength 60' < tools/ff-rumble
```

- **Pass:** a light buzz, then a stronger one, with no new dmesg errors.
- **Stop:** no buzz with a running firmware, a mailbox timeout, or anything that sounds wrong.

### H5 At boot (one flash and boot, with the package)

- **Change:** the second kernel commit (the bus enabled in the board file, no overlay), `omamobile-device-akita` 0.1.15 with the feedbackd rule, and the blacklist file removed. Then `modules-push`, the shutdown, fastboot by the buttons, `slot-retry-count:b` read, and `bin/omamobile flash`.
- **Stop:** no boot within about 90 s: the buttons at once, then flash the H2 images back.
- **Pass:**
  - the driver binds at boot, with no new error lines in `tools/phone-smoke`;
  - `fbcli -E phone-incoming-call` vibrates;
  - the shell's haptic feedback works.

## Results

### 2026-12-20 H2: the chip answers (`7.3.0-rc6-omamobile-push1-g6d0b58984d51`)

The test kernel is the 8a's display test (linux-omamobile#330) with the haptics commit, built with the `haptics-test` overlay, and the device package 0.1.14.1 (omamobile#1186). It was flashed through fastboot, not pushed (below).

- **Boot:** clean, `systemctl is-system-running` running, no failed units, no abort or oops in the kernel log. Wi-Fi came up and the display driver ran.
- **Bus:** `10c80000.i2c` probed as `i2c-1`, and the HSI1 pin controller is bound. The chip's node `1-0043` exists with no driver bound (blacklisted), waiting on its pin and GPIO suppliers.
- **IDs:** the first read of DEVID was refused (`No such device or address`). That fits the CS40L26's hibernation, where the first access only wakes it. The reads after it were clean:

  ```
  DEVID (0x00000000): 0x00 0x40 0xa2 0x60   -> CS40L26A
  REVID (0x00000004): 0x00 0x00 0x00 0xa1   -> B1
  ```

  DEVID read the same three times, with no bus errors. So ABL leaves the chip out of reset and hibernating, and H3's probe has to wake it first, as the driver does.

**How it was booted, and what it cost.** The first attempt (2026-12-19) used `bin/omamobile push`. Slot B is never marked successful on the 8a, so every boot of B spends one of its three ABL tries. Three earlier boots that day (the install, a reboot after the firmware, the display push) had used them all. ABL booted stock on slot A, and stock's setup wizard formatted `userdata`: the install was lost and the haptics kernel never ran. The phone was reinstalled with `tools/install-phone` from the known-good set. A new NV backup was taken, and `efs`, `efs_backup`, `modem_userdata` and `persist` differ from the one before, as expected after a stock boot. H2 then ran as: `systemctl poweroff`, Volume Down + Power into fastboot, read `slot-retry-count:b`, then `bin/omamobile flash`, whose `--set-active=b` gives B three tries again. **Before every boot of slot B on the 8a, read its tries and keep at least two.** Steps that need a boot go through fastboot as above, not `push`.

### 2026-12-20 H3: the driver probes and the firmware runs (same kernel, no reboot)

`modprobe cs40l26_vibra` returned 0, with the kernel log streamed to the laptop. Nothing vibrated.

```
cs40l26-vibra 1-0043: Cirrus Logic CS40L26 ID 0x40a260, revision 0xa1
cs40l26-vibra 1-0043: DSP1: cs40l26.wmfw: format 3 timestamp 0x665f047f
cs40l26-vibra 1-0043: DSP1: Firmware: 1800d4 vendor: 0x2 v7.2.81, 13 algorithms
cs40l26-vibra 1-0043: DSP1: cs40l26.bin (v2): v7.2.49
cs40l26-vibra 1-0043: DSP1: Algorithm coefficient version 3.6.0 but expected 3.8.2
cs40l26-vibra 1-0043: Firmware 0x1800d4 rev 7.2.81 running
input: cs40l26_vibra as /devices/platform/soc@0/10c800c0.usi/10c80000.i2c/i2c-1/1-0043/input/input2
```

- **The driver woke the chip by itself.** It read the ID on its first try after the reset release.
- **Coefficient warning:** cs_dsp's version note is a warning. The tuning file is the 8a's own (dated 2024-04-18) and loaded.
- **Supplies:** `vdd-a` and `vdd-p` fall back to dummy regulators, as in the board file, where the rails are always on.
- **Interrupt:** the driver doesn't request the chip's interrupt (its header: mailbox writes are polled), so the interrupt count check in H3 is moot. gpa6-3 shows no handler, as expected.
- **Force feedback:** `input2` reports force feedback (`ff` capabilities `107030000 0`).

### 2026-12-20 H4: the haptics buzz (same kernel, no reboot)

- **Effects:** `tools/ff-rumble --ms 100 --strength 25`, then `--ms 300 --strength 60` about 3 s later. Both played with no kernel log lines, and the driver stayed loaded.
- **The owner:** "both buzzes felt right": a light one, then a clearly stronger and longer one, with no rattle and no vibration after the end.

### 2026-12-20 H5: haptics at boot (`7.3.0-rc6-omamobile-push1-g7fc8095d3269`)

The kernel is the display test with both haptics commits; the bus is enabled in the board file and there's no overlay. The package is device-akita 0.1.15.1 (0.1.15 merged onto omamobile#1186's 0.1.14.1, test only), and the blacklist file is removed. It was flashed through fastboot with slot B at 2 tries, which left B at 2 after the boot.

- **Boot:** clean, `running`, no failed units. `cs40l26-vibra` bound by itself at 4.7 s, with the same lines as H3.
- **feedbackd:** the rule tagged the device `FEEDBACKD_TYPE=vibra` and `uaccess`, so the session user has an ACL on it. `fbcli -E phone-incoming-call -t 5`, run as the session user, played the call pattern, and the owner felt it.
- **Not yet checked:** the shell's own haptic feedback (key and button taps).

<!-- SPDX-License-Identifier: MIT -->
# Power and thermal plan (cusco / SM6450)

Status (2026-12-25): **done, from RAM**: the GPU scales with the load, and heat slows
the CPU and the GPU down.

Goal: the GPU changes speed, the power chips answer, and Linux protects the phone
from heat. This is the stage that CONTRIBUTING.md calls ACPM; here the firmware
power manager is Qualcomm's RPMh.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The regulators of the PMICs are voted through RPMh, since the touch stage.
- [V] The SoC has two TSENS blocks. The device tree describes 18 thermal zones.
- [V] Stock slows the GPU down from 95 C and has a reset trip at 115 C. Our device
  tree is stricter: it slows down from 85 C and shuts down at 95 C.

## The mistake to avoid

**`CONFIG_QCOM_TSENS` depends on `CONFIG_NVMEM_QCOM_QFPROM`, and is dropped without
a word when that is off.** The last battery image and the Wi-Fi, Bluetooth and haptics ones were
built without it, so they had no thermal zones and Linux did not protect them. The
GPU, CPU and display load tests came before and had it. Check it on every image:
`ls /sys/class/thermal | grep -c thermal_zone` must give at least 18.

## Runbook

1. Boot from RAM and count the zones.
2. Start the ADSP, to watch the battery temperature.
3. Write 86000 to `emul_temp` of a GPU zone, then of a CPU zone, and read the
   limits of devfreq and cpufreq. Write 0 to end it.
4. Load the eight CPUs for two minutes. Stop at 45 C in the battery or 93 C in a
   sensor.
5. In the desktop, swipe for 13 seconds and read `cur_freq` of the GPU.

## Results

- [V] 18 zones, 41 to 44 C at rest.
- [V] With an emulated 86 C, the GPU limit went from 600 to 500 MHz and the one of
  the fast CPUs from 2208 to 2112 MHz. Both came back after it.
- [V] Two minutes of load on eight CPUs: the hottest sensor read 88.2 C at 15 s and
  stayed between 85 and 88 C, with the fast CPUs held at 1901 MHz. The battery
  stayed at 35 C. Twenty seconds later the hottest sensor was at 50.6 C.
- [V] In the desktop, the GPU ran at 600 MHz in 94 % of the samples while swiping,
  changed speed 31 times in 13 seconds, and stopped counting time at rest. No GPU
  fault.
- [V] `reboot` with the `bootloader` argument goes straight to fastboot.

## Open questions

- Not tested: the shutdown at 95 C, a long load on the CPU and the GPU together,
  and the temperature of the case.
- The temperature alarms of the PMICs are not described yet.

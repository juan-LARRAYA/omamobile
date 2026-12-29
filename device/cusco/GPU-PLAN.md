<!-- SPDX-License-Identifier: MIT -->
# GPU plan (cusco / SM6450, Adreno 710)

Status (2026-12-25): **the GPU draws the Omamobile desktop**, from RAM, at 295
to 600 MHz. The kernel changes were tested on the bring-up branch. They were
then sorted into a reviewable series (`cusco-pr/02-gpu`), which has not
booted on the phone yet.

Goal: Mesa's `freedreno` on the mainline `msm` driver, at the speeds and
levels of the stock device tree, with thermal limits.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] Mesa 26.3.3 names it `FD710`. The GMU firmware reports v4.0.7.
- [V] The firmware is three files: GMU, SQE and the signed ZAP shader. They
  come from the phone's own stock firmware. They are not in this repository
  and must not be published.
- [V] `gpucc-parrot.c` in Motorola's GPL kernel-msm (`MMI-U2UU34.40-24-7`)
  gives the clocks. The GPUCC also takes `GCC_GPU_SNOC_DVM_GFX_CLK`.
- [V] The GMU has no DEMET clock.
- [V] Speeds that every factory speed bin has: 295, 345, 500 and 600 MHz, at
  levels 56, 64, 128 and 192. Some bins go higher; those are not described.
- [V] The GPU's temperature sensors are 11 and 12 of `tsens0`.

## Design

- `cx`, `mx` and `gfx` are voted only at levels of the stock table.
- The device tree adds the GPU, GMU, GPUCC, their SMMU, SMEM and the hardware
  lock that SMEM needs.
- The GPU is a cooling device at 85 C, from its own two sensors.

## Results

| Test | Result |
| --- | --- |
| Pixel test, 1080x2400, 295 MHz | no wrong pixel, 421 frames per second, 44 C |
| Desktop on the simple framebuffer | no GPU fault, 47 C |
| Swipe between home pages, 295 MHz | 60 frames per second |
| Swipe between home pages, up to 600 MHz | 117 frames per second on a 120 Hz panel, 43 C |

`CONFIG_DMABUF_DEBUG=y` gave a black screen and `Flag cache` faults: it hands
`msm` a scatter table with zero lengths. Leave it off.

## Risks

- A wrong level or clock can hang the phone. Recovery is holding power and
  volume down for 10 to 15 seconds, which returns to stock Android.
- The 85 C limit has not been reached, so it is not tested at temperature.

## Runbook

1. Put the three firmware files, taken from this phone, in the RAM image.
2. Boot with `fastboot boot`. **Never flash it.** Storage drivers stay out.
3. Load `gpucc-sm6450`, then `msm`. Read `dmesg` for GMU and GPU faults.
4. Stop at the first fault, and keep the log.

## Open questions

- The higher speeds need the phone's speed bin from its fuse.
- Bandwidth votes and ACD are not described.

<!-- SPDX-License-Identifier: MIT -->
# Display plan (cusco / SM6450, Tianma VTDR6115)

Status (2026-12-25): **the panel runs at 1080x2400 and 120 Hz on the mainline
`msm` driver**, from RAM, with brightness and DPMS. The owner confirmed a
clean picture on the glass. That was the bring-up branch. The reviewable
series (`cusco-pr/03-display`) differs in one compression value, described
below, and has not booted on the phone yet.

Goal: replace the bootloader's framebuffer with DPU, DSI and a panel driver.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] DPU 8.3, DSI 2.6, a PHY that works as `qcom,sm8450-dsi-phy-5nm`, and
  the Tianma version of the panel. The panel measures 69 x 155 mm.
- [V] The panel takes DSC 1.1 video: two slices of 540x12, 10 bits per
  component, 8 bits per pixel, over four lanes.
- [V] The sequences and timings come from the stock device tree.

## What it took

1. **The MDSS reset takes the phone down**, so the device tree leaves it out.
   The driver stops the bootloader's interface (INTF1) and waits 40 ms
   instead. Without that, panel commands fail with -110.
2. `mdss_gdsc` does not come back once it is off, so it stays on.
3. The byte and pixel clocks need `CLK_OPS_PARENT_ENABLE`: they only accept a
   new setting while the DSI PLL runs.
4. `byte0_div` must not pass its rate to its parent. With that flag the byte
   clock was half of what it should be (`dsi_err_worker: status=4`).
5. The DSC output buffer is half the usual size: 299, not 599.
6. The panel and the encoder must use the same DSC parameters. The stock
   sequence sends a fixed set whose first `range_max_qp` is 8; the kernel's
   table has 4. The bring-up branch changed the encoder to 8. The series
   sends the panel the encoder's own set, so shared code stays as it is.

**A screenshot does not prove the glass.** `grim` copies memory: with causes 5
and 6 present the screenshot was perfect and the panel showed noise. Ask the
owner, or look at a photo.

## Results

| Test | Result |
| --- | --- |
| Refresh rate | 120 Hz |
| Underruns, DSI errors, GPU faults | 0 |
| DPMS off and on | 5 of 5, no kernel message |
| Brightness slider | the register follows it; the owner saw it change |

## Risks

- The panel supplies stay as the bootloader leaves them. No voltage was
  changed. Ask the owner before Linux controls any of them.
- A hang needs power and volume down for 10 to 15 seconds.

## Runbook

1. Boot from RAM with `fastboot boot`. **Never flash it.**
2. Load `dispcc-sm6450`, the panel driver and `msm`. The screen blinks once.
3. Read `dmesg` for `dsi_err`, underruns and warnings.
4. Ask the owner how the glass looks before you call it working.

## Open questions

- 60 and 90 Hz are not described.
- The panel rails are not described.
- The other panel for this phone, `csot_vtdr6115`, is not supported.

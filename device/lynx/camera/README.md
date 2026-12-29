<!-- SPDX-License-Identifier: MIT -->
# Pixel 7a camera settings

These are reference profiles for the local GS201 camera stack in
[the hardware report](https://github.com/omamobile/omamobile/issues/36#issuecomment-7670657830).
No package installs them. Use them only with matching camera nodes, drivers
and power sequencing. They do not enable cameras on a stock installation.

## Extract offline

Use your own lynx camera HAL. Tested with CP2A.260605.012. Keep the HAL,
output files and any per-device calibration private. From the repository
root, with HAL set to the absolute path of your own liblyric_hwl.so, run

```sh
set -eu
umask 077
: "${HAL:?set HAL first}"
out=$(mktemp -d)
python3 -m venv "$out/env"
py="$out/env/bin/python"
"$py" -m pip install --require-hashes --only-binary :all: -r tools/camera-requirements.txt
"$py" tools/extract-camera-data --hal "$HAL" --sensor lynx-imx712 -d "$out" --no-phy
"$py" tools/extract-camera-data --hal "$HAL" --sensor lynx-imx787 -d "$out" --phy-output "$out/lynx-dcphy.bin"
for file in lynx-imx712.bin lynx-imx787.bin lynx-dcphy.bin; do
    test -s "$out/$file"
done
printf 'Private output in %s\n' "$out"
```

Stop on any error. A HAL can contain several IMX712 providers. The extractor
requires a unique matching mode and its own initialization sequence. The
Pixel 9a selector uses a different Bayer order. The default `all` is for
the Pixel 7 Pro.

## Check the routes

Run `omacam --list` as the session user. Compare the full IDs against
`lenses.toml` before using it. Looking up the sensor name alone confuses
the two IMX712 modules. The paths below refer to the tested device tree.

| Role | Bus | Receiver | Sensor mode |
| --- | --- | --- | --- |
| Main | USI1 | CSIS 1, three C-PHY trios | IMX787 2312 × 1736 |
| Front | USI2 | CSIS 4, four D-PHY lanes | IMX712 2104 × 1536 |
| Ultrawide | USI3 | CSIS 0, four D-PHY lanes | IMX712 2104 × 1536 |

The main camera used 270° rotation and the LC898129 focus driver.
The simple IPA profiles express RAW10 black level 64 as 4096. Check a
neutral target and text orientation on each lens. Test preview and JPEG
capture separately. The session needs access to the system DMA heap for
processed preview. Do not grant global write access. Expect dropped
frames and occasional receiver errors. Colour on both IMX712 modules
still needs visual confirmation.

<!-- SPDX-License-Identifier: MIT -->
# Pixel 9 Pro XL (Komodo) fuel-gauge model check

This optional host check catches a wrong MAX77779 table, a swapped pack
and a change in the interpretation of the aging fields before a bench
trial. It reads local files only. It cannot identify the installed
battery, verify the report's origin or approve an image for boot.

## Why validate the source

On a development phone after a gauge power-on reset, the charger reported
Full while the gauge reported 70%. Linux withheld the charge estimates.
The status comes from the charger and the percentage comes from RepSOC.
A voltage reading or a charger state cannot select the pack. See the
[Linux gauge](https://github.com/omamobile/linux-omamobile/blob/ec98bdbef9ba39686b8fdf6748914d31b2089178/drivers/power/supply/max77779_battery.c#L724-L824).

An independent Komodo device tree had matching model words, raw parameter
words and version numbers for all three packs. Its aging tables had the
same lengths but different field positions. Applying Android 16 offsets
to those rows would change both FullSOCThr and MiscCfg. The checker
therefore accepts one reviewed file by SHA-256. It never guesses the
format of an unknown revision.

The expected configuration is the initial row of the Android 16
[aging table](https://android.googlesource.com/kernel/google-modules/bms/+/ca6a968e9502b20862abca3204c359743306756b/maxfg_common.h#135).
The [model helper](https://android.googlesource.com/kernel/google-modules/bms/+/ca6a968e9502b20862abca3204c359743306756b/max77779_fg_model.c#1010)
updates two 16-bit fields. This comparison does not reproduce learned
state or establish which row a different release or an aged pack needs.

## Run on a host

Use Python 3.9+ in `device/komodo/bringup`. The tests need no device or
network. For the source check, supply the exact bytes of the public
[Komodo DTSI](https://android.googlesource.com/kernel/devices/google/caimito/+/38a058681d6cefbb95200dc8a5348939773eb9d6/dts/zuma-komodo-battery-data.dtsi)
from the linked revision. Keep source data and generated files outside the
repository.

```sh
python3 -B test_komodo_profile.py
python3 -B komodo_profile.py "$DTSI"
```

A source-only pass reports three profiles and a null `matches_report`.
It makes no choice between packs.

## Compare an existing candidate DTB

This additional mode needs Python libfdt and a trusted compiled board
DTB. Obtain the pack code independently from the **same installed pack**.
The Android 16 [EEPROM provider](https://android.googlesource.com/kernel/google-modules/bms/+/ca6a968e9502b20862abca3204c359743306756b/google_eeprom.c#205)
reads the BRID byte at offset 0x17. The [driver](https://android.googlesource.com/kernel/google-modules/bms/+/ca6a968e9502b20862abca3204c359743306756b/max77779_fg.c#2249)
uses that code when there is no override. Keep a local JSON report with
exactly two fields. `pack_code` is the integer BRID (1, 2 or 4) and
`profile_selected_by_reader` must be false. Stop if the measurement is
missing, the pack has changed or the report's provenance is uncertain.

```sh
python3 -B komodo_profile.py "$DTSI" --candidate "$DTB" --report "$REPORT"
```

The comparison checks the Komodo root, gauge path and address, the lab
board's 2 mΩ sense-resistor setting, then all 32 model and 22 parameter
words. A mismatch returns a nonzero status. A match says only that the
two arrays agree with this reference and report. The program does not
measure the physical resistor, test gauge loading or check the charger's
settings. No calibration, reader, model generator or boot hook is included.

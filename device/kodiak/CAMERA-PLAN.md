<!-- SPDX-License-Identifier: MIT -->
# Camera plan: LWIS 53-node subsystem, LM3644 flash, regulators, and privacy gates (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 LWIS sysfs (`53/53` nodes), `3a1ca000.i2c` / `3a1cd000.i2c` DT topology, and idle regulator state (`0` active camera rails in `/sys/class/regulator/`, `13/104` total system regulators enabled) hardware-verified; mainline bindings and disabled `ti,lm3644` + `lwis-*` DTS nodes compiled and schema-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue on Slot B (`ro=1`), read-only sysfs and devfs inspection (`find /sys -maxdepth 4 -name '*lwis*'`, `ls -l /dev/lwis* /sys/class/regulator/`) enumerated all `53` live LWIS sysfs nodes (`ispfe=5`, `ispbe=11`, `sensor=4`, `pwrseq=5`, `gcv=7`, plus `lwis_top`, `flash_lm3644`, `tof_tarasque`, `jpu`, `barghest`, `bastet`, `taotie_front`, `taotie_uw`) with `/dev/lwis-flash-lm3644` absent in static rescue devfs (`BRINGUP-NOTES.md` later confirmed `lwis-flash-lm3644` at `i2c@3a1ca000` `i2c-addr=0x63`). Offline on `linux-omamobile` local staging branches (not yet published on GitHub: `malibu-tier5-peripherals` and `malibu-tier6-soc-complete`), `leds-lm3644.o` (`ARCH=arm64 LLVM=1 W=1`), `google,malibu-lwis.yaml`, and disabled `ti,lm3644` (`0x63` on `3a1ca000.i2c`) + `lwis-*` DTS nodes passed compile, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Torch / flash (`lm3644` on `3a1ca000.i2c`)** via mainline `leds-lm3644` behind a gated bring-up overlay, independent of the ISP/sensor stack.
2. **Power & bus foundation** (`3a1ca000.i2c`, `3a1cd000.i2c`, `sgm38122`, `rt6166`, CPM `ISPFE`/`ISPBE` domains, and `dw-i3c` `-ECANCELED` bus recovery) with runtime regulators claimed safely before register access.
3. **Fail-closed camera privacy & power gates** ensuring sensors/ISP never stream when muted/locked or unpowered, and keeping UFS calibration partitions `ro=1`.
4. **ISP/sensor capture path** (LWIS vs V4L2/libcamera split + userspace RAW HDR/color-calibration pipeline).

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier5-peripherals`, `malibu-tier6-soc-complete` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 Live LWIS sysfs inventory (`D1/`)

| Group / Node | Count / State in Rescue | Evidence |
| --- | --- | --- |
| Total LWIS sysfs nodes | `53` live nodes observed in sysfs | `D1/live sysfs` (`find /sys -maxdepth 4 -name '*lwis*'`) [V] |
| `ispfe` | `5` nodes; thermal zone `ISPFE` returns `-ENODATA` while unpowered | `D1/live sysfs` (`/sys/class/thermal/thermal_zone*`) [V] |
| `ispbe` | `11` nodes; thermal zone `ISPBE` returns `-ENODATA` while unpowered | `D1/live sysfs` (`/sys/class/thermal/thermal_zone*`) [V] |
| `sensor` | `4` nodes (`bastet`, `taotie-front`, `taotie-uw`, `barghest`); read-only `REG_IO` returns `-125` (`-ECANCELED`, `lwis-i3c-proxy-dev: Cannot find I3C instance`) | `D1/live sysfs`, `D1/BRINGUP-NOTES.md` [V] |
| `pwrseq` | `5` nodes (`lwis-pwrseq-{base,rmain,fmain,ruw,rtele}`) | `D1/live sysfs`, `D1/BRINGUP-NOTES.md` [V] |
| `gcv` | `7` nodes | `D1/live sysfs` [V] |
| Named LWIS devices | `lwis_top`, `flash_lm3644`, `tof_tarasque`, `jpu`, `barghest`, `bastet`, `taotie_front`, `taotie_uw` | `D1/live sysfs`, `D1/BRINGUP-NOTES.md` [V] |
| Flash char device (`/dev/lwis-flash-lm3644`) | Absent in static rescue `/dev`; `BRINGUP-NOTES.md` confirms `lwis-flash-lm3644` (`492:30`, `i2c-addr=0x63` on `i2c@3a1ca000`) | `D1/devfs` (`ls -l /dev/lwis*`), `D1/BRINGUP-NOTES.md` [V] |
| Runtime regulators in rescue | `0` active camera regulators while idle (total system regulators `104`, `13` enabled in `/sys/class/regulator/*/state`) | `D1/live sysfs` (`/sys/class/regulator/`) [V] |

### 1.2 Camera-adjacent I2C buses, PMICs, and flash (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| `i2c@3a1ca000` (`google,i2c-mbu`, `i2c_designware`, `status = "okay"`) | Live DT children: `rt6166@77` (`richtek,rt6160`) and `sgm38122@29` (`sgm,sgm38122`); `flash@0` (`lwis-flash-lm3644`, `i2c-addr=0x63`) | `D1/live DT`, `D1/BRINGUP-NOTES.md` [V] |
| `i2c@3a1cd000` (`google,i2c-mbu`, `i2c_designware`, `status = "okay"`) | Live DT children: `sgm38122@29` (`sgm,sgm38122`), `cs40l27b@43`, `st21nfc@8`, `tiusb2e11@3E` | `D1/live DT` [V] |
| Stock `/flash@0` DT node | Standalone DT node `/flash@0` (`compatible = "google,lwis-i2c-device"`, `name = "flash"`, `i2c-addr=0x63` on `i2c@3a1ca000`) | `D1/live DT`, `D1/BRINGUP-NOTES.md` [V] |
| Mainline `ti,lm3644` staging | Disabled `ti,lm3644` (`0x63` under `3a1ca000.i2c`) in `malibu-kodiak.dts`; `leds-lm3644.o` builds `W=1` clean | `L/malibu-tier5-peripherals` (local staging branch) [V] |
| Mainline LWIS schema & stubs | `google,malibu-lwis.yaml` + disabled `lwis-*` nodes in `malibu.dtsi`; schema and `malibu-kodiak.dtb` clean (`CHECK_DTBS=y W=1`) | `L/malibu-tier6-soc-complete` (local staging branch) [V] |
| Missing runtime regulators & CPM domains | Camera rails (`sgm38122` / `rt6166` / PMIC LDOs) and CPM `ISPFE`/`ISPBE` domains remain off when idle (`ISPFE`/`ISPBE` `-ENODATA`); mainline must claim rails and power domains via `pm_runtime` before probe | `D1/live sysfs` [I] |
| `dw-i3c` `-ECANCELED` recovery | Sensors/actuators using `dw-i3c-master` (`snps,dw-i3c-master-1.00a`) or `i2c_designware` abort transfers with `-ECANCELED` (`-125`) when the I3C proxy instance or target rails/clocks are absent; requires `dw-i3c-master` binding and bounded quiesce/reset recovery before retry | `D1/BRINGUP-NOTES.md`, `L/` [I — verify on mainline sensor bring-up] |

---

## 2. Design and options

1. **Decouple `leds-lm3644` torch from LWIS:**
   - Mainline already ships `drivers/leds/leds-lm3644.c` (`ti,lm3644`). Rather than blocking torch on the full LWIS ISP/sensor stack, bind `lm3644` directly on `3a1ca000.i2c` at `0x63` (`BRINGUP-NOTES.md`) behind a gated bring-up overlay (confirming reset/torch GPIO and supply rails before enabling).
2. **Claim PMIC/sub-PMIC regulators and CPM `ISPFE`/`ISPBE` domains before bus transactions:**
   - Because camera regulators are off in rescue and `ISPFE`/`ISPBE` thermal zones return `-ENODATA` while powered off, regulator (`sgm38122`, `rt6166`, `da9188`/`max77779`) and CPM domain dependencies must be wired in DT and enabled before any I2C/I3C sensor probe or MMIO read, preventing both SError aborts and `dw-i3c` `-ECANCELED` aborts.
3. **Fail-closed privacy gate & bounded `dw-i3c` `-ECANCELED` recovery:**
   - Any future camera daemon or capture service must verify privacy-mute state and regulator/bus health before opening a stream, refusing capture when muted or unpowered. On `-ECANCELED`, quiesce/reset the bus and cap retries instead of spinning or touching unpowered registers.
4. **Keep all camera/flash/LWIS DT nodes `status = "disabled"` until overlay-verified:**
   - Follow `CONTRIBUTING.md` §6.1: `malibu.dtsi` and `malibu-kodiak.dts` keep `status = "disabled"`; each gate enables a single node via overlay.

---

## 3. What was built (local staging branches on `linux-omamobile`, not yet published on GitHub)

| Local staging branch | Subject | Scope |
| --- | --- | --- |
| `malibu-tier5-peripherals` (not yet published) | `arm64: dts: google: add disabled Tier 5 peripheral nodes for Kodiak and Grizzly` | Disabled `ti,lm3644` (`0x63`) node under `3a1ca000.i2c` in `malibu-kodiak.dts`; `leds-lm3644.o` compiled `LLVM=1 W=1` (`0` warnings/errors) |
| `malibu-tier6-soc-complete` (not yet published) | `dt-bindings: google: add Malibu Tier 6 thermal, RTC, pKVM, AoC, and LWIS bindings`; `arm64: dts: google: add Malibu Tier 6 ... nodes` | `google,malibu-lwis.yaml` + disabled `lwis-*` nodes in `malibu.dtsi`; `dt_binding_check` and `CHECK_DTBS=y W=1` (`0` errors/warnings; pending human DCO) |

---

## 4. Risks

- **SError on unpowered `ISPFE`/`ISPBE` MMIO:** `ISPFE` and `ISPBE` are powered down in idle/rescue (`-ENODATA` in thermal sysfs). Reading ISP/CSIS/GCV/JPU registers without active CPM power domains and clocks aborts the SoC.
- **`lm3644` I2C address / shared `3a1ca000.i2c` bus conflict:** Stock DT places `/flash@0` (`google,lwis-i2c-device`) alongside `rt6166@77` and `sgm38122@29` on `3a1ca000.i2c`. Probing `lm3644` without verifying its exact I2C address, reset/enable GPIO, and regulator rail could NACK or disturb camera sub-PMICs.
- **Flash thermal / overcurrent:** Enabling torch LEDs above safe current/timeout limits can overheat or brown out the rail; test with low brightness and short timeout first.
- **`dw-i3c` `-ECANCELED` loops:** Unbounded I3C/I2C retries against unpowered sensors can wedge the bus controller or flood `dmesg`.

---

## 5. Gated runbook

Ask the human before any flash, reboot, or hardware-affecting test (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate C0 — Read-only LWIS sysfs, I2C DT, and regulator baseline (completed on D1)

- **Commands:** Read-only sysfs/devfs/DT inspection (writes nothing): `find /sys -maxdepth 4 -name '*lwis*'`, `ls -l /dev/lwis-flash-lm3644 /sys/class/regulator/`, `grep -l enabled /sys/class/regulator/*/state`, `ls /sys/firmware/devicetree/base/i2c@3a1ca000/ /sys/firmware/devicetree/base/flash@0/`, and `cat /sys/block/sd*/ro`.
- **Expect/Pass:** `53/53` LWIS sysfs nodes enumerated, `0` active camera regulators (`13/104` total system regulators enabled), `3a1ca000.i2c` shows `rt6166@77` and `sgm38122@29`, `ro=1` across all 108 UFS nodes.
- **Stop if:** Any UFS node is not `ro=1` or an unexpected SError/fault appears in `dmesg`.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate C1 — Offline compile & DT schema check (completed for `leds-lm3644` & `lwis-*` stubs)

- **Commands:** Build local staging branch `malibu-tier6-soc-complete` (not yet published on GitHub) with `ARCH=arm64 LLVM=1 W=1`, `leds-lm3644.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree`.
- **Expect/Pass:** `0` compiler/schema warnings or errors; all camera/flash nodes remain `status = "disabled"`.
- **Stop if:** Any `W=1` warning or DT validation error.
- **Rollback:** Fix branch commit before hardware testing.
- **Risk:** None.

### Gate C2 — `3a1ca000.i2c` (`i2c-google-malibu`) read-only bus & `lm3644` address probe

- **Commands:** RAM-boot Slot B with an overlay enabling `3a1ca000.i2c` (all camera/flash client drivers blacklisted); verify `rt6166@77`, `sgm38122@29`, and `/flash@0` I2C address/GPIO wiring read-only via sysfs/DT and `dmesg`.
- **Expect/Pass:** `3a1ca000.i2c` probes cleanly with `0` bus timeouts or `-ECANCELED` storms; UFS `ro=1` intact.
- **Stop if:** I2C controller timeout, NACK flood, or sub-PMIC glitch.
- **Rollback:** Reboot without overlay.
- **Risk:** Low-medium.

### Gate C3 — `leds-lm3644` torch bring-up behind overlay (bounded low brightness)

- **Commands:** With `lm3644` I2C address, enable GPIO, and `sgm38122`/`rt6166` supply verified in C2, enable `ti,lm3644` via overlay (`leds-lm3644` blacklisted at boot), stream `/dev/kmsg`, `modprobe leds-lm3644`, and pulse low torch brightness for 1 s then set `0`.
- **Expect/Pass:** `/sys/class/leds/*torch*` registers cleanly, pulses briefly on human-observed device, and returns to `0`.
- **Stop if:** I2C write error, LED fails to turn off, or regulator drop.
- **Rollback:** Write `0` to brightness, reboot without overlay.
- **Risk:** Medium (physical LED current draw; announce to human).

### Gate C4 — Runtime regulators, `dw-i3c` `-ECANCELED` recovery, and privacy-gate sensor probe

- **Commands:** Enable camera PMIC rails (`sgm38122`/`rt6166`) and verify camera rails remain active in `/sys/class/regulator/*/state` before loading a sensor/LWIS probe; test fail-closed privacy gate block (no stream when camera access is muted/disabled) + clean `dw-i3c` `-ECANCELED` recovery on a dark/gated sensor.
- **Expect/Pass:** Regulators claim cleanly (surviving 30 s late-init cleanup), `-ECANCELED` recovers without hanging bus, privacy gate refuses stream when locked/muted.
- **Stop if:** SError on unpowered ISP/sensor block, regulator fault, or privacy gate bypass.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Medium-high.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Read-only LWIS & regulator sysfs checks (`find /sys -maxdepth 4 -name '*lwis*'`, `ls -l /dev/lwis* /sys/class/regulator/` — writes nothing): `53` live LWIS nodes (`ispfe=5`, `ispbe=11`, `sensor=4`, `pwrseq=5`, `gcv=7`, `lwis_top`, `flash_lm3644`, `tof_tarasque`, `jpu`, `barghest`, `bastet`, `taotie_front`, `taotie_uw`), `0` active camera regulators (`13/104` total system regulators enabled), `/dev/lwis-flash-lm3644` absent in static rescue `/dev` (`BRINGUP-NOTES.md` confirms `lwis-flash-lm3644` at `i2c-addr=0x63` on `i2c@3a1ca000`).
  - Live DT (`i2c@3a1ca000`): `rt6166@77` (`richtek,rt6160`), `sgm38122@29` (`sgm,sgm38122`), standalone `/flash@0` (`google,lwis-i2c-device`).
- **2026-12-05 (Offline compile & schema check on local staging branches `malibu-tier5-peripherals` and `malibu-tier6-soc-complete`, not yet published on GitHub):**
  - `leds-lm3644.o`, `google,malibu-lwis.yaml`, and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` passed with `0` warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Which exact reset/torch GPIO and `sgm38122`/`rt6166` regulator rails are needed to drive `/flash@0` (`flash_lm3644`, `0x63` on `i2c@3a1ca000`) under mainline `leds-lm3644` on `kodiak`?
2. Which exact `sgm38122`, `rt6166`, and `da9188`/`max77779` rails map to each of the 4 camera sensors (`barghest`, `bastet`, `taotie_front`, `taotie_uw`) and `tof_tarasque`?
3. Will `kodiak` camera capture use a ported LWIS driver or mainline V4L2/CSI-2 sensor + ISP drivers, and which sensors run over `dw-i3c` vs `i2c_designware`?

## Mainline 7.3 hardware findings (2026-12-15)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written.

- `[V]` **LSIO-S/E I2C/I3C buses, `rt6166`, and `leds-lm3644` (M/):** with a read-only probe overlay (`kodiak-cam-lsio-rails-c406.dtbo`, built offline on top of `davidsilvasmith/linux-omamobile` branch `kodiak-cam-i3c-cpm-c390` at commit `2e95f142b58d`; updated successor with `regulator-boot-on` published on branch `kodiak-cam-lsio-rails-c410` at commit `1a5b4f98e20d`) enabling LSIO-S/E nodes and camera rails, `7` platform devices bound (`3bcd2020.google-malibu-sgia`, `3bdcb000`/`3a1ca000` `i2c_designware`, `3bdc7000`/`3bdc8000`/`3a1c6000`/`3a1c7000` `dw-i3c-master`) with `5` `i3c` devices and `rt6166-regulator` (`0-0077`, `enabled` at `3200000 uV`; `ldo_22s` `1850000 uV`, `PP1350_CAM` `1350000 uV`). `malibu-lsios-{i2c1,i3c2,i3c3}-apb` report `0 Hz` from CPM `GET_RATE` in `clk_summary` while core clocks report `200 MHz` (`lsios`) / `197 MHz` (`lsioe`) with `0` SErrors. `leds-lm3644` (`/sys/class/leds/white:torch`, `max_brightness=36`) stepped safely `18 -> 0`.
- `[U]` Runtime `sgm38122@29` regulator probe and V4L2/CSI-2 sensor streaming remain `[U]`.

<!-- SPDX-License-Identifier: MIT -->
# Touch, haptics, and fingerprint plan: synaptics_tcm_touch, cs40l27b, and qbt/Trusty (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 touchscreen (`da2c000.spi` / `/dev/input/event1` `synaptics_tcm_touch`), haptics (`3a1cd000.i2c` / `cs40l27b@43` `/dev/input/event2` `cs40l26_input`), and fingerprint/Trusty (`qbt` / `gti.0` / `persist` & `mfg_data` `ro=1`, Trusty TIPC unbound `-ENOENT`) facts hardware-verified; mainline Tier 6–7 bindings, driver matches, and disabled DTS nodes compiled and schema-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue on Slot B with all `108` UFS nodes `ro=1`, `da2c000.spi` hosts `touchscreen@0` (`synaptics,tcm-spi` -> `/dev/input/event1`, handlers `event1 qbt_touch`, `X[0..13439] Y[0..29919]`) with `gti.0` sysfs reporting `"result: "` prefixed values; `3a1cd000.i2c` hosts `cs40l27b@43` (`cirrus,cs40l27b` -> `/dev/input/event2` `cs40l26_input`); and `/dev/trusty-ipc-dev0` (`trusty:virtio`) is unbound (`-ENOENT`), keeping RPMB and `persist`/`mfg_data` read-only (`ro=1`). Offline on `linux-omamobile` local staging branches (not yet published on GitHub: `malibu-tier6-soc-complete` and `malibu-tier7-spmi-drivers`), `cs40l26-vibra.o`, `synaptics_tcm.o`, `spi-dw-mmio.o`, `i2c-designware-platdrv.o`, YAML schemas, and disabled DTS nodes passed `ARCH=arm64 LLVM=1 W=1 KCFLAGS="-Werror"`, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Touchscreen (`synaptics,tcm-spi` on `da2c000.spi`)**: reliable multi-touch input (`1344x2992` scaled coordinates) on mainline without `goog_touch_interface` / Android vendor dependencies.
2. **Haptics (`cs40l27b@43` on `3a1cd000.i2c`)**: working `cs40l26-vibra` force-feedback (`/dev/input/event*`) with clean `FF_RUMBLE` / `FF_PERIODIC` handling in `feedbackd` and userspace, decoupled from `cs40l26_codec@snd` / AoC TDM.
3. **Fingerprint / Trusty (`qbt` + `trusty:virtio` + RPMB guard)**: preserve `persist`/`mfg_data` and RPMB `ro=1` invariants until Trusty TIPC (`trusty-ipc`, `storageproxyd`) and sensor HAL integration are verified.

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier6-soc-complete`, `malibu-tier7-spmi-drivers` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 Touchscreen (`synaptics,tcm-spi` on `da2c000.spi`) (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live DT & SPI controller | `spi@da2c000` (`compatible = "google,spi"`, driver `dw_spi_mmio`, `status = "okay"`) hosts `touchscreen@0` (`compatible = "synaptics,tcm-spi"`, `status = "okay"`) | `D1/live DT` [V] |
| Live evdev node | `/dev/input/event1` (`name = "synaptics_tcm_touch"`, handlers `event1 qbt_touch`, `uniq = "google_touchscreen"`, abs bounds `X[0..13439]`, `Y[0..29919]`) | `D1/procfs` (`/proc/bus/input/devices`) [V] |
| Live `gti.0` sysfs quirk | `/sys/devices/virtual/goog_touch_interface/gti.0` sysfs attributes prefix results with `"result: "` (`result: 0`, `result: locked`, `result: 1`, `result: PASS`); `BRINGUP-NOTES.md` also documents direct Linux evdev operation with `offload_enabled=0`, `v4l2_enabled=0`, `force_active=1`, `sensing_enabled=1`, `irq_enabled=1` (`self_test=PASS`) | `D1/live sysfs`, `D1/BRINGUP-NOTES.md` [V] |
| Mainline touch & SPI staging | `syna,s3908.yaml` (`synaptics,tcm-spi`), `google,malibu-spi.yaml` (`google,spi`), `drivers/input/touchscreen/synaptics_tcm.c` (`synaptics,tcm-spi` OF match + `tcm-spi` SPI ID), `drivers/spi/spi-dw-mmio.c` (`google,spi` + `google,malibu-spi` via `dw_spi_pssi_init`), disabled `aoss_pg_spi2` (`google,spi`) in `malibu.dtsi`, disabled `touchscreen@0` (`"synaptics,tcm-spi", "syna,s3908"`) in `malibu-kodiak.dts` | `L/malibu-tier7-spmi-drivers` (local staging branch) [V] |

### 1.2 Haptics (`cs40l27b@43` on `3a1cd000.i2c`) (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live DT & I2C bus | `i2c@3a1cd000` (`compatible = "google,i2c-mbu"`, driver `i2c_designware`, `i2c-8`) hosts `cs40l27b@43` (`compatible = "cirrus,cs40l27b"`, `status = "okay"`) and child `cs40l26_codec@snd` (`compatible = "cs40l26-codec"`, `status = "okay"`) | `D1/live DT` [V] |
| Live evdev & FF caps | `/dev/input/event2` (`cs40l26_input`, Product `0xa270`, Version `0x00b2`, `/devices/platform/3a1cd000.i2c/i2c-8/8-0043/input/input2`, `EV = 200001`, `FF = 124020000 0`) | `D1/procfs` (`/proc/bus/input/devices`) [V] |
| `FF_PERIODIC` fallback note | `cs40l26-vibra` exposes force-feedback effects via Linux input FF (`FF_RUMBLE` / `FF_PERIODIC` depending on firmware/wavetable availability). Userspace (`feedbackd` / test tools) must probe `EVIOCGBIT(EV_FF)` at runtime and fall back cleanly to `FF_RUMBLE` / gain-scaled effects if `FF_PERIODIC` or OWT waveforms are absent or firmware is not yet loaded | `D1/procfs`, `device/cheetah/HAPTICS-TORCH-PLAN.md` [I] |
| Mainline haptics & I2C staging | `cirrus,cs40l26.yaml` (`cirrus,cs40l27b`), `drivers/input/misc/cs40l26-vibra.c` (`cirrus,cs40l27b` OF match), `snps,designware-i2c.yaml` + `i2c-designware-platdrv.c` (`google,i2c-mbu`), disabled `lsioe_i2c0` (`google,i2c-mbu`) in `malibu.dtsi`, disabled `cs40l27b@43` (`"cirrus,cs40l27b", "cirrus,cs40l26a"`) in `malibu-kodiak.dts` | `L/malibu-tier6-soc-complete`, `L/malibu-tier7-spmi-drivers` (local staging branches) [V] |

### 1.3 Fingerprint and Trusty (`qbt` / RPMB `ro=1` / `trusty:virtio`) (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live Trusty DT & rescue state | `/trusty` (`compatible = "android,trusty-smc-v1"`, `8` child nodes); `trusty:virtio` is unbound in rescue (`tipc_create_channel` returns `-ENOENT`, `errno = 2`), `/dev/trusty-ipc-dev0` absent | `D1/live DT`, `D1/devfs`, `D1/dmesg` [V] |
| Live `qbt` / RPMB read-only audit | Read-only sysfs/devfs checks verified `persist` and `mfg_data` `ro = 1`, no `/dev/sg*` RPMB device node exposed, `/dev/trusty-ipc-dev0` absent, `gti.0/self_test` = `result: PASS`, and `synaptics_tcm_touch` active on `/dev/input/event1` (zero writes to NV, RPMB, or Trusty) | `D1/live sysfs`, `D1/devfs` [V] |
| Touch-coupled `qbt` handler | `/dev/input/event1` (`synaptics_tcm_touch`) carries `qbt_touch` handler in Stock D1, indicating ultrasonic touch-to-fingerprint coordination (no panel LHBM required, unlike Goodix optical LHBM on `cheetah`) | `D1/procfs`, `D1/dmesg` [V/I] |
| Mainline Trusty staging | Disabled `trusty` (`android,trusty-smc-v1`, `android,trusty-irq-v1`, `android,trusty-log-v1`, `android,trusty-virtio-v1`) in `malibu.dtsi`; `trusty*.o` compiles `W=1` clean | `L/malibu-tier6-soc-complete` (local staging branch) [V] |

---

## 2. Design and options

1. **Use mainline `synaptics_tcm` directly on `da2c000.spi` (`dw_spi_mmio`):**
   - `synaptics_tcm.c` matches `synaptics,tcm-spi` alongside `syna,s3908`, and `spi-dw-mmio.c` matches `google,spi` on local staging branch `malibu-tier7-spmi-drivers`. Bring up touch cleanly via `/dev/input/event*` first without requiring Android `goog_touch_interface` (`gti.0`) or `qbt_touch` hooks.
2. **Validate `cs40l27b@43` haptics (`cs40l26-vibra`) independently of `cs40l26_codec@snd` and AoC:**
   - Keep `cs40l26_codec@snd` disabled until AoC ASoC TDM is brought up (`AUDIO-PLAN.md`). For `cs40l26-vibra`, ensure `feedbackd` / userspace queries `EV_FF` bitmasks cleanly and falls back gracefully when `FF_PERIODIC` or custom wavetables are not loaded.
3. **Keep `qbt` / Trusty / RPMB fail-closed until full Trusty + TDP copy verification:**
   - Never expose `/dev/sg*` RPMB or `persist`/`mfg_data` read-write during bring-up. Follow `device/cheetah/FINGERPRINT-PLAN.md`'s read-only TDP/NV-copy isolation model (`storageproxyd` operating only on verified read-only copies, never live UFS NV partitions) once `trusty` and `qbt` sensor kernel/userspace pieces are scoped.

---

## 3. What was built (local staging branches on `linux-omamobile`, not yet published on GitHub)

| Local staging branch | Subject | Scope |
| --- | --- | --- |
| `malibu-tier6-soc-complete` (not yet published) | `cs40l27b` binding + `cs40l26-vibra` match + disabled `cs40l27b@43` & `trusty` DTS | `cirrus,cs40l26.yaml`, `cs40l26-vibra.c`, `malibu.dtsi` (`trusty`), `malibu-kodiak.dts` (`cs40l27b@43`) |
| `malibu-tier7-spmi-drivers` (not yet published) | Reconcile `synaptics,tcm-spi`, `google,i2c-mbu`, and `google,spi` drivers + DTS | `syna,s3908.yaml`, `snps,designware-i2c.yaml`, `google,malibu-spi.yaml`, `synaptics_tcm.c`, `i2c-designware-platdrv.c`, `spi-dw-mmio.c`, `malibu.dtsi`, `malibu-kodiak.dts` |

Checks (local staging branch `malibu-tier7-spmi-drivers`, offline): `synaptics_tcm.o`, `cs40l26-vibra.o`, `spi-dw-mmio.o`, `i2c-designware-platdrv.o`, `trusty*.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (pending human DCO `Signed-off-by:`).

---

## 4. Risks

- **Unexpected continuous haptic vibration:** A stuck waveform or misconfigured IRQ/power rail on `cs40l27b@43` can leave the LRA actuator vibrating continuously. Always announce haptic tests to the human holding/monitoring the phone (`AGENTS.md` §1) and test short, low-gain pulses first.
- **Touch controller firmware / IRQ storm on `da2c000.spi`:** Wrong SPI polarity/mode or missing reset/IRQ pinctrl can wedge `da2c000.spi` or flood interrupts. Keep `synaptics_tcm` blacklisted at boot and load manually with `dmesg -w`.
- **RPMB / `persist` / `mfg_data` tampering:** Writing RPMB or `persist`/`mfg_data` outside a verified Trusty `storageproxyd` flow can desynchronize secure storage or break factory fingerprint/KeyMint state. Keep `ro=1` and `/dev/sg*` blocked until a gated Trusty fingerprint runbook is approved.

---

## 5. Gated runbook

Ask the human before any flash, reboot, or physical haptic buzz (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate T0 — Read-only evdev, `gti.0`, `qbt`/RPMB, and `ro=1` baseline (completed on D1)

- **Commands:** Read-only procfs/sysfs/devfs inspection (writes nothing): `cat /proc/bus/input/devices`, `grep . /sys/devices/virtual/goog_touch_interface/gti.0/*`, `ls -l /dev/sg* /dev/trusty-ipc-dev0 2>&1`, `dmesg | grep -E 'qbt|trusty'`, `grep '^PARTNAME=' /sys/class/block/sd*/uevent`, and `cat /sys/class/block/sd*/ro /sys/block/sd*/ro`.
- **Expect/Pass:** `event1` reports `synaptics_tcm_touch` (`X[0..13439] Y[0..29919]`), `event2` reports `cs40l26_input` (`0xa270`), `persist` and `mfg_data` report `ro=1`, `/dev/sg*` and `/dev/trusty-ipc-dev0` are absent, `sda..sde/ro == 1`.
- **Stop if:** Any UFS disk/partition has `ro != 1` or RPMB/TIPC appears writable unexpectedly.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate T1 — Offline compile, `dt_binding_check`, and `CHECK_DTBS` (completed)

- **Commands:** Build local staging branch `malibu-tier7-spmi-drivers` (not yet published on GitHub) with `ARCH=arm64 LLVM=1 W=1 KCFLAGS="-Werror"`, `synaptics_tcm.o`, `cs40l26-vibra.o`, `spi-dw-mmio.o`, `i2c-designware-platdrv.o`, `trusty*.o`, `dt_binding_check`, and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`.
- **Expect/Pass:** `0` errors, `0` warnings; `touchscreen@0`, `cs40l27b@43`, and `trusty` remain `status = "disabled"`.
- **Stop if:** Any `W=1` warning or DT schema failure.
- **Rollback:** Fix branch commit before hardware testing.
- **Risk:** None.

### Gate T2 — `da2c000.spi` + `synaptics_tcm` touch bring-up

- **Commands:** RAM-boot Slot B with an overlay enabling `aoss_pg_spi2` (`da2c000.spi`) and `touchscreen@0` (`synaptics_tcm` blacklisted at boot); stream `/dev/kmsg`, `modprobe spi-dw-mmio` and `modprobe synaptics_tcm`, verify `evtest` touch coordinates against `1344x2992` panel bounds.
- **Expect/Pass:** `synaptics_tcm` probes `synaptics,tcm-spi` cleanly, registers `/dev/input/event*` with `ABS_MT_POSITION_X/Y`, and reports accurate single/multi-touch events without SPI timeouts.
- **Stop if:** SPI transfer timeouts, IRQ storm, or firmware-reflash prompt.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Low-medium.

### Gate T3 — `3a1cd000.i2c` + `cs40l27b@43` haptics bring-up (announce to human)

- **Commands:** RAM-boot Slot B with an overlay enabling `lsioe_i2c0` (`3a1cd000.i2c`) and `cs40l27b@43` (`cs40l26_vibra` blacklisted at boot); stream `/dev/kmsg`, `modprobe cs40l26_vibra`, inspect `EVIOCGBIT(EV_FF)` capabilities (`FF_RUMBLE` vs `FF_PERIODIC`), and trigger a single short low-gain pulse (`fftest`).
- **Expect/Pass:** `cs40l26-vibra` probes `cirrus,cs40l27b` (`0x43`) without I2C errors, exposes FF device, and produces a clean short pulse without continuous buzzing.
- **Stop if:** I2C timeout, firmware load failure, or continuous vibration.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Low-medium (physical vibration; announce first).

### Gate T4 — `trusty:virtio` & `qbt` fingerprint scoping (`ro=1` preserved)

- **Commands:** Only after `trusty` IPC/virtio driver is enabled and verified with AoC/GPU: verify `/dev/trusty-ipc-dev0` and `com.android.trusty.apploader` read-only (`storageproxyd` pointed solely at read-only RAM copies, `persist`/`mfg_data` `ro=1`, `/dev/sg*` RPMB writes disabled), then capture `qbt` sensor driver/HAL requirements from extracted factory binaries.
- **Expect/Pass:** Trusty TIPC channel opens cleanly without touching UFS NV partitions or RPMB.
- **Stop if:** Any write attempt to `/dev/sg*` RPMB or `persist`/`mfg_data`, or Trusty SMC panic.
- **Rollback:** Keep `trusty` / fingerprint units disabled and reboot without overlay.
- **Risk:** Medium-high.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Touchscreen (read-only `/proc/bus/input/devices` and `/sys/devices/virtual/goog_touch_interface/gti.0/*` — writes nothing): `/dev/input/event1` (`synaptics_tcm_touch`, handlers `event1 qbt_touch`, `uniq=google_touchscreen`, `X[0..13439] Y[0..29919]`), `gti.0` attributes report `"result: "`-prefixed values (`self_test` -> `result: PASS`).
  - Haptics (`/proc/bus/input/devices` — writes nothing): `/dev/input/event2` (`cs40l26_input`, Product `0xa270`, Version `0x00b2`, `EV=200001`, `FF=124020000 0`) on `3a1cd000.i2c` (`cs40l27b@43`).
  - Fingerprint / Trusty (read-only sysfs/devfs checks — writes nothing): `persist` and `mfg_data` `ro=1`, `/dev/sg*` and `/dev/trusty-ipc-dev0` absent (`tipc_create_channel` returns `-ENOENT`), `gti.0/self_test` returns `result: PASS`.
- **2026-12-05 (Offline compile & schema check on local staging branch `malibu-tier7-spmi-drivers`, not yet published on GitHub):**
  - `synaptics_tcm.o`, `cs40l26-vibra.o`, `spi-dw-mmio.o`, `i2c-designware-platdrv.o`, `trusty*.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Does mainline `synaptics_tcm.c` require `kodiak`-specific reset/IRQ GPIO timing or firmware config beyond `synaptics,tcm-spi` on `da2c000.spi`?
2. Which `cs40l27b` wavetable/firmware (`cs40l26.wmfw` / `.bin`) is extracted by `tools/extract-vendor-firmware -d kodiak`, and does `cs40l26-vibra` require `FF_PERIODIC` fallback in `feedbackd` when OWT wavetables are not loaded?
3. What exact Qualcomm/QBT kernel interface (`qbt_handler` / SPI vs touch-coupled IRQ) and Trusty `g*` TA does `kodiak`'s ultrasonic fingerprint sensor use once `trusty:virtio` is bound?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (author sign-off pending).

### M1. Synaptics TouchComm touch on `da2c000.spi` (cold boot and across `s2idle`)

- `[V]` **Bring-up (M/):** `synaptics-tcm` (`#358`) binds on `spi0.0` (controller reports `S3916TGA1A0`, `TouchComm v1`, `13440x29920`, `10` objects) and registers `event1` (`Synaptics TouchComm Touchscreen`, `1739:0`), mapped to `DSI-1`. Interrupts count up on real touches.
- `[V]` **Root cause of the post-`s2idle` failure:** on a cold boot, before the AoC firmware starts, `malibu-aoss-spi2` runs at `38.4 MHz`. `dw_spi_mmio_probe()` caches that as `dws->max_freq` and `dw_spi_setup()` caches `rx_sample_dly`. After the AoC boots the shared AOSS clock runs at `192 MHz`, and `dw_spi_hw_init()` on the first resume reprogrammed the stale values (`BAUDR=0x2`, `RX_SAMPLE_DLY=0x1`, a `96 MHz` SCLK), so every TouchComm read returned `d2 ff ff ff` and timed out.
- `[V]` **Fix:** `spi-dw-core.c` recomputes the sample delay whenever `max_freq` changes, and `spi-dw-mmio.c` re-reads the clock rate on runtime and system resume while holding a runtime PM reference across system sleep. With it, three consecutive `s2idle` cycles (before AoC, after AoC, and under a full desktop) leave `BAUDR=0x0a`, `RX_SAMPLE_DLY=0x05`, `0` TouchComm timeouts and no manual SPI rebinds. Draft PR: `omamobile/linux-omamobile#391` (`kodiak-spi-dw-clk-sync`, author sign-off pending).
- `[U]` Real finger taps after wake were confirmed on one pre-sleep tap only; a repeated post-wake finger test by a person is still open. Synthetic input (`uinput`) was not used as evidence.
- `[V]` **Haptics:** `cs40l26` binds the CS40L27B (`ID 0x40a270`, rev `0xb2`); `FF_RUMBLE` works through `event2` (`cs40l26_input`). Draft PR: `omamobile/linux-omamobile#384` (CS40L27B `0xb2` DSP map and wake `-EAGAIN` `DEVID` retry).

### Mainline 7.3 follow-up (2026-12-15)

- `[V]` **`spi-dw` 192 MHz sync, `gpio-keys`, and `feedbackd` haptics (M/):** `dw_spi_mmio` (`da2c000.spi`) + `synaptics-tcm` (`spi0.0`, `/dev/input/event1`) tracked `malibu-aoss-spi2` from `38.4 MHz` pre-AoC to `192 MHz` post-AoC and kept `0` SPI errors across a detached `s2idle` cycle alongside Waydroid (`irq 57`: `56 -> 78`, `irq 58`: `9 -> 14`). `gpio-keys` (`/dev/input/event0`, keys `114/115/116`, IRQs `54/55/56`) and `cs40l26_vibra` (`/dev/input/event2`, `feedbackd` `full` profile, `fbcli -E button-pressed` rc `0`) passed on Slot B.
- `[U]` Post-wake multi-tap human finger verification and hardware fingerprint (`trusty:virtio` / `qbt`) remain `[U]`.

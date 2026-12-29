<!-- SPDX-License-Identifier: MIT -->
# Power plan: CPUfreq, devfreq, thermal, watchdogs, PMIC/SPMI, and s2idle prep (kodiak / malibu)

Goal: (1) maintain fail-closed thermal, watchdog, and USB-C gadget protections during RAM-only bring-up, (2) bind Malibu SPMI (`spmi@ebf1000`) and `max77779` PMIC/charger/fuel-gauge/TCPC drivers cleanly alongside `da9188` without breaking USB NCM, (3) tune CPUfreq/devfreq/CPM power domains, and (4) prepare safe `s2idle` enforcement (`[s2idle]` instead of `[deep]`) before any suspend or battery-drain measurements.

**Status (2026-12-05):** **Baseline telemetry hardware-verified read-only on Stock D1 (no live battery-drain measurements taken yet); mainline Tier 1 WDT/CPM, Tier 2 SPMI/TCPC, and disabled Tier 5 `max77779` SPMI bindings/DTS compiled and schema-verified offline.** On Kodiak Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-rescue on Slot B (`ro=1`), read-only sysfs checks observed all 3 CPUfreq policies, 15 devfreq clamps, 104 regulators (13 enabled), 19 thermal zones (13 valid, 6 unpowered `-ENODATA`), 2 watchdogs (`google_wdt`), `da9188-rtc`, and 8 unbound `spmi@ebf1000` entries. Reading `/sys/power/mem_sleep` returned `s2idle [deep]` (confirming `deep` is selected by default unless `mem_sleep_default=s2idle` is enforced on mainline), `/sys/class/power_supply` and `/sys/class/typec` are empty in rescue, and suspend with the modem active remains deferred until `s2idle` and modem wake are verified. Offline on `linux-omamobile` local staging branches (not yet published on GitHub: `malibu-tier1-core`, `malibu-tier2-usb2`, and `malibu-tier5-peripherals`), the drivers, bindings, and disabled DTS nodes compiled cleanly (`ARCH=arm64 LLVM=1 W=1`, `0` errors/`0` warnings) and passed `dt_binding_check` + `CHECK_DTBS=y W=1` (`0` errors/warnings).

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue hardware measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` draft PRs (`omamobile/linux-omamobile` `#357`, `#363`, `#364`, `#372`, `#392`, `#395`, `#397`, unmerged, pending human DCO) and local/fork staging (`malibu-tier5-peripherals`, `kodiak-malibu-dts-c97`)

---

## 1. Facts with evidence

### 1.1 CPU topology, CPUfreq, and devfreq clamps (`D1/live sysfs`)

| What | Value | Source |
| --- | --- | --- |
| CPU cores online | `7` cores: `6x 0xd8b` (rev 1) + `1x 0xd8c` (rev 0) | `B1/NOTES.md`, `D1/sysfs` [V] |
| `policy0` (`cpus 0,1`) | `394000..2649000` kHz (`cur 1632000` in snapshot); governor `schedutil` (`sched_pixel conservative powersave performance schedutil`) | `D1/cpufreq` [V] |
| `policy2` (`cpus 2,3,4,5`) | `394000..3379000` kHz (`cur 3379000` in snapshot); governor `schedutil` | `D1/cpufreq` [V] |
| `policy6` (`cpu 6`) | `788000..4109000` kHz (`cur 788000` in snapshot); governor `schedutil` | `D1/cpufreq` [V] |
| Devfreq clamps (`15` total, `powersave`) | `codec3p_clamp` (`100..600` MHz), `cpuacc_clamp` (`107..533` MHz), `dpu_clamp` (`277.466..672` MHz, cur `356`), `dsu_target` (`691..1920` MHz), `fabdisp_clamp` (`100..480` MHz), `fabhbw_clamp` (`178..1066` MHz), `fabmed_clamp` (`178..711` MHz), `fabstby_clamp` (`192..576` MHz), `fabsyss_clamp` (`100..400` MHz), `g2d_clamp` (`150..711` MHz), `gcv_clamp` (`115..672` MHz), `gmc_clamp` (`421..4800` MHz), `ispbe_clamp` (`115..672` MHz), `ispfe_clamp` (`115..711` MHz), `memss_clamp` (`175..1200` MHz) | `D1/devfreq` [V] |

### 1.2 Thermal zones, watchdogs, and pstore (`D1/live sysfs`)

| What | Value | Source |
| --- | --- | --- |
| Thermal zones (`19` total) | `13/19` active and valid (hottest `DSU` `29000..30000` mC, `CME` `28000` mC; thermistors `7622..9934` mC; `0` faults); `6/19` unpowered subsystem zones (`GPU`, `TPU`, `AUR`, `ISPFE`, `ISPBE`, `AOSS`) return `-ENODATA` | `D1/live sysfs` (`/sys/class/thermal/thermal_zone*/{type,temp}`) [V] |
| Watchdogs (`google_wdt`) | `watchdog0` (`200c4000.watchdog_cl0`) and `watchdog1` (`200c5000.watchdog_cl1`); expose `dev`, `device`, `power`, `subsystem`, `uevent` (no `identity`/`state`/`timeout`/`bootstatus`/`nowayout` sysfs attributes); mainline driver `google-malibu-wdt.c` in [`omamobile/linux-omamobile#392`](https://github.com/omamobile/linux-omamobile/pull/392) (draft) | `D1/live sysfs` (`/sys/class/watchdog/watchdog*`), `B1/NOTES.md`, `omamobile/linux-omamobile#392` [V] |
| `pstore` / `ramoops` | Present, `0` crash files in `/sys/fs/pstore/` | `D1/live pstore` (`/sys/fs/pstore/`) [V] |

### 1.3 PMICs, SPMI, USB-C, battery, and sleep state (`D1/live sysfs`, `L/`)

| What | Value | Source |
| --- | --- | --- |
| `da9188` PMIC & RTC | `google,da9188mfd` (`-gpio`, `-regulator`, `-rtc`, `-vgpio`) loaded in rescue; `da9188-rtc` bound at `rtc0`; `104` regulators registered, `13` enabled | `D1/live sysfs` (`/sys/class/rtc/rtc0/name`, `/sys/class/regulator/*/state`) [V] |
| `spmi@ebf1000` (`google,smartdv-spmi`) | Enumerates `8` unbound entries in rescue (no bound `driver` symlink): `0-01` `max77779sp`, `0-02` `max77779i2cm`, `0-03` `max77779chrg`, `0-04` `max77759tcpc-spmi`, `0-05` `max77779vimon`, `0-06` `max77779fg`, `0-0f` `max77779pmic`, `spmi-0` | `D1/live sysfs` (`/sys/bus/spmi/devices/*`) [V] |
| `max77779` DT / module compat mismatch | Stock D1 DT uses `maxim,max77779fg-spmi` / `maxim,max77779chrg-spmi` under `spmi@ebf1000` while stock DLKMs ship `max77779-*-i2c.ko`; Omarchy `7.3.0-rc6` modules declare `maxim,max77779-fg` / `maxim,max77779-charger`; Tier 5 local staging branch reconciles `maxim,max77779-{pmic,charger,fg}-spmi` bindings and disabled DTS nodes | `D1/live DT`, `D1/vendor modules`, `L/malibu-tier5-peripherals` [V] |
| Power supply & Type-C | `/sys/class/power_supply` and `/sys/class/typec` empty in rescue; USB gadget `a210000.dwc3` active (`configured`, `high-speed`, `maximum_speed: super-speed`) | `D1/live sysfs` (`/sys/class/power_supply`, `/sys/class/typec`, `/sys/class/udc/*`) [V] |
| Stock battery capacity | Li-ion, `charge_full ~5265 mAh`; live battery drain on `kodiak` has not been measured yet | `B1/NOTES.md` [V] |
| Sleep state & modem gate | `/sys/power/mem_sleep` is `s2idle [deep]`; `0/8` MBFS debugfs domains visible in rescue; `suspend_stats` (`success=0`, `fail=0`); suspend with modem active remains disabled/unverified | `D1/live sysfs` (`/sys/power/mem_sleep`, `/sys/power/suspend_stats/*`), `D1/live sysfs` (`ro=1`) [V] |
| Mainline CPM + `s2idle` behavior | Mainline `clk-google-malibu-cpm` + `s2idle` wakeup latency and battery drain have not yet run on hardware | `L/` [I — pending Gate P4] |

---

## 2. Design and options

1. **Keep USB-C / Type-C (`tcpci_*`, `max77779-*`) isolated from rescue until dead-man-guarded:** USB NCM (`a210000.dwc3`) is the sole link during tethered RAM bring-up (`BRINGUP-NOTES.md` explicitly excludes `tcpci_*` and `max77779-*` in rescue). Bring up `spmi-google-malibu` + `max77779` PMIC/FG/charger read-only first, then `tcpci_maxim_spmi` behind a detached USB dead-man timer (`systemd-run --unit=x-deadman --on-active=90 <undo>`; `tools/usbc-deadman` only knows the Pixel 7 Pro's MAX77759 and refuses on kodiak).
2. **Reconcile `max77779` SPMI compatible strings:** Local staging branch `malibu-tier5-peripherals` keeps `maxim,max77779-{pmic,charger,fg}-spmi` disabled in `malibu-kodiak.dts` alongside YAML bindings so mainline `max77779*` drivers can add SPMI `of_match_table` entries without breaking I2C boards.
3. **Classify idle thermal zones explicitly:** Thermal monitors on Malibu must treat `-ENODATA` on powered-off subsystem zones (`GPU`, `TPU`, `AUR`, `ISPFE`, `ISPBE`, `AOSS`) as idle telemetry rather than sensor faults, while preserving strict alerting on active SoC/PMIC zones (`DSU`, `CME`, thermistors).
4. **Fail closed on `[deep]` sleep:** Any suspend or power-drain gate must refuse to suspend when `/sys/power/mem_sleep` defaults to `[deep]` instead of `[s2idle]` (note `device/kodiak/device.conf` `VENDOR_CMDLINE` will need `mem_sleep_default=s2idle` before any suspend run), and keep modem sleep gated off until modem wakeup is proven.
5. **Honest power evidence:** Never claim power-savings or battery baselines without `max77779fg` bound and cable-out `tools/power-ab` discharge measurements.

---

## 3. What was built (published draft PRs and local staging branches on `linux-omamobile`)

| Branch / PR | Subject | Scope |
| --- | --- | --- |
| [`omamobile/linux-omamobile#397`](https://github.com/omamobile/linux-omamobile/pull/397) (`kodiak-malibu-cpm`, draft) | `clk: google: add Malibu CPM I/O clock, reset, genpd, regulator, and IRQ controller` | CPM power domains, clocks, and 64-line IRQ controller (`s2idle` wakeup) |
| [`omamobile/linux-omamobile#392`](https://github.com/omamobile/linux-omamobile/pull/392) (`kodiak-malibu-wdt-s2idle`, draft) | `watchdog: google-malibu-wdt: add Malibu boot watchdog driver with 105 s s2idle reload` | `200c4000` / `200c5000` WDT driver and `105 s` `s2idle` reload |
| [`omamobile/linux-omamobile#357`](https://github.com/omamobile/linux-omamobile/pull/357), [`#363`](https://github.com/omamobile/linux-omamobile/pull/363), [`#364`](https://github.com/omamobile/linux-omamobile/pull/364), [`#372`](https://github.com/omamobile/linux-omamobile/pull/372), [`#395`](https://github.com/omamobile/linux-omamobile/pull/395) (drafts) | MAX77779 SPMI, DA9188 RTC, reboot-mode, CPM thermal, and DWC3 PM | `max77779*` SPMI drivers, `da9188-rtc`, `max77779sp-reboot-mode`, `malibu-cpm-thermal`, `dwc3-google-malibu` PM |
| `malibu-tier5-peripherals` / `kodiak-malibu-dts-c97` (local/fork staging) | `dt-bindings: peripherals: add Malibu Tier 5 ...`; disabled SoC/board DTS nodes | Reconciled `maxim,max77779-{pmic,charger,fg}-spmi` bindings + disabled `pmic@f`, `charger@3`, `fuel-gauge@6` in `malibu-kodiak.dts` |

---

## 4. Risks

- **USB-C link loss on TCPC/PHY probe:** Binding `tcpci_maxim_spmi` or changing `dwc3-google-malibu` role control can drop USB gadget NCM and lock out SSH until reboot. Always run Type-C steps behind a detached dead-man undo timer and verify via a fresh SSH login.
- **Unpowered PMU/subsystem register reads:** Reading registers on powered-off domains (e.g., `GPU`/`TPU`/`AOSS` while clocks/domains are down) causes synchronous SoC aborts (SError). Use kernel sysfs/regmap only.
- **Watchdog reset (~60 s):** Booting without `google-malibu-wdt` taking over `200c4000.watchdog_cl0` / `200c5000.watchdog_cl1` resets the phone after ~60 s.
- **Deep sleep (`[deep]`) vs `s2idle`:** Triggering suspend while `/sys/power/mem_sleep` selects `[deep]` or while `modem_mtk` sleep is unverified risks an unrecoverable sleep hang (forced restart needed).

---

## 5. Gated runbook

Ask the human before any flash, reboot, or suspend run (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate P0 — Read-only power/thermal/SPMI/sleep baseline (completed on D1)

- **Commands:** Read-only sysfs/pstore inspection (writes nothing): `grep . /sys/class/thermal/thermal_zone*/type`, `cat /sys/class/thermal/thermal_zone*/temp`, `ls -la /sys/class/watchdog/watchdog*/ /sys/fs/pstore/`, `grep . /sys/devices/system/cpu/cpufreq/policy*/{scaling_cur_freq,scaling_min_freq,scaling_max_freq,scaling_governor}`, `grep . /sys/class/devfreq/*/cur_freq`, `ls -l /sys/bus/spmi/devices/*/driver /sys/class/power_supply/ /sys/class/typec/`, `cat /sys/power/mem_sleep`, and `cat /sys/block/sd*/ro`.
- **Expect/Pass:** 19 thermal zones (13 active, 6 idle `-ENODATA`, 0 faults), `watchdog0`+`watchdog1` present, `da9188-rtc` at `rtc0`, 8 `spmi@ebf1000` entries enumerated (unbound in rescue), `ro=1` across all 108 UFS nodes.
- **Stop if:** Any thermal zone reports unexpected fault or > 60 °C idle, `pstore` shows crash files, or any UFS node is not `ro=1`.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate P1 — Offline compile & schema check of Tier 1/2/5 power & SPMI changes (completed)

- **Commands:** Build local staging branch `malibu-tier5-peripherals` (not yet published on GitHub) with `ARCH=arm64 LLVM=1 W=1` and run `dt_binding_check` + `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` + `checkpatch.pl --strict --no-tree`.
- **Expect/Pass:** `0` errors/`0` warnings on `clk-google-malibu-cpm.o`, `google-malibu-wdt.o`, `spmi-google-malibu.o`, `tcpci_maxim_spmi.o`, `max77779*.o`, and `google/malibu-kodiak.dtb`.
- **Stop if:** Any `W=1` warning or DT schema failure.
- **Rollback:** Fix branch commit before hardware test.
- **Risk:** None.

### Gate P2 — Mainline `spmi-google-malibu` + `max77779` FG/PMIC read-only bring-up

- **Commands:** RAM-boot Slot B with an overlay enabling `pmic@f` and `fuel-gauge@6` (compatible aligned to SPMI driver, `charger@3` and `tcpc` still disabled, `max77779_battery` blacklisted at boot); stream `/dev/kmsg` and `modprobe max77779_battery` manually.
- **Expect/Pass:** `spmi-google-malibu` binds `spmi@ebf1000`, `/sys/class/power_supply/*` exposes battery voltage, current, SOC, and temperature matching ~5265 mAh pack; USB gadget NCM stays connected; all UFS nodes remain `ro=1`.
- **Stop if:** SPMI timeout/NACK, regulator glitch, kernel oops, or USB drop.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Medium (first live SPMI driver bind on mainline).

### Gate P3 — `tcpci_maxim_spmi` & `max77779` charger under USB dead-man switch

- **Commands:** Follow the shared two-stage ladder in [`USB-C-PLAN.md`](USB-C-PLAN.md) (Gates U3 and U4): enable `charger@3` at a 500 mA USB2 limit first (Gate U3), then wrap `tcpc@4` (`max77759tcpc-spmi@4`) under the generic dead-man form (`systemd-run --unit=x-deadman --on-active=90 sh -c 'echo "blacklist tcpci_maxim_spmi" > /etc/modprobe.d/x-deadman.conf; systemctl reboot'`, which blacklists the TCPC driver and reboots into Slot B without the overlay) with the hardware watchdog armed (Gate U4), test USB cable replug, confirm over a fresh SSH login (`tools/phone-ssh --fresh`), then stop the timer (`systemctl stop x-deadman.timer`).
- **Expect/Pass:** `/sys/class/typec/port0` reports sink/device role cleanly; charging current (500 mA initial limit) and USB gadget NCM survive cable replug.
- **Stop if:** Fresh SSH login fails (let the `x-deadman` timer reboot into Slot B without the overlay, and/or the watchdog reset).
- **Rollback:** The `x-deadman` timer's reboot into Slot B without the overlay, then the hardware watchdog reset if even that fails. Not run on kodiak yet `[U]`.
- **Risk:** Medium-high (can sever USB SSH link).

### Gate P4 — Enforce `[s2idle]` & measure cable-out idle/suspend drain

- **Commands:** Confirm `/sys/power/mem_sleep` selects `[s2idle]` (refuse if `[deep]`), verify CPM MBFS domains and `da9188-rtc` wakealarm, keep modem sleep isolated, run a timed sleep through `logind` (`rtcwake -m no -s 15` followed by `systemctl suspend`, never `rtcwake -m freeze` so systemd/Omamobile sleep hooks stay active), then run a cable-out fuel-gauge discharge check (`tools/power-ab --suspend systemd`).
- **Expect/Pass:** Clean `s2idle` entry and RTC wake, zero kernel/UFS errors, measured `mW`/`mA` drain recorded from `max77779fg`.
- **Stop if:** `mem_sleep` reads `[deep]`, phone fails to wake on RTC/Power key after 30 s, or `pstore` logs a panic.
- **Rollback:** Force restart (hold Power ~30 s) -> fastboot -> Slot B without sleep trigger.
- **Risk:** Medium.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - CPUfreq: `policy0` (`394..2649` MHz, `cur 1632`), `policy2` (`394..3379` MHz, `cur 3379`), `policy6` (`788..4109` MHz, `cur 788`).
  - Devfreq: `15` clamps in `powersave` (`dpu_clamp` `356` MHz, `dsu_target` `691` MHz, `gmc_clamp` `421` MHz, `memss_clamp` `175` MHz).
  - Thermal/WDT/Pstore: `19/19` thermal zones (`13/19` active, hottest `DSU` 29–30 °C / `CME` 28 °C; `6/19` unpowered `-ENODATA`, `0` faults); `watchdog0`/`watchdog1` (`google_wdt`) present; `pstore` `0` files.
  - Regulators/SPMI/Sleep (read-only sysfs checks — writes nothing): `104` regulators (`13` enabled via `/sys/class/regulator/*/state`); `da9188-rtc` at `rtc0`; `8` unbound `spmi@ebf1000` entries; `/sys/class/power_supply` and `/sys/class/typec` empty; `/sys/power/mem_sleep` = `s2idle [deep]`; `0/8` MBFS debugfs domains visible; no live battery drain measured yet.
- **2026-12-05 (Offline compile & schema check on local staging branches `malibu-tier1-core`, `malibu-tier2-usb2`, and `malibu-tier5-peripherals`, not yet published on GitHub):**
  - `ARCH=arm64 LLVM=1 W=1`: `0` errors/`0` warnings across `clk-google-malibu-cpm.o`, `google-malibu-wdt.o`, `spmi-google-malibu.o`, `tcpci_maxim_spmi.o`, `max77779.o`, `gpio-max77779.o`, `max77779_battery.o`, `max77779_charger.o`, and `google/malibu-kodiak.dtb`.
  - `dt_binding_check` and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` (`dt-validate 2026.9`): `0` errors, `0` warnings; `checkpatch.pl --strict --no-tree`: `0` warnings/checks on Tier 5 commits (excluding human DCO placeholder).

### 6.2 Open questions

1. Which exact driver patches align mainline `max77779_battery` / `max77779_charger` / `max77779` MFD (`maxim,max77779-{pmic,charger,fg}`) with the SPMI `maxim,max77779-{pmic,charger,fg}-spmi` bindings on `spmi@ebf1000`?
2. Which bootloader/kernel parameter or CPM configuration switches `/sys/power/mem_sleep` from `s2idle [deep]` to `[s2idle]` and exposes all 8 MBFS domains on mainline?
3. What are the measured active, idle, and `s2idle` battery drain baselines on Kodiak once `max77779fg` is bound?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (`#357`, `#363`, `#364`, `#372`, `#392`, `#397`, author sign-off pending).

- `[V]` **PMIC and battery (M/):** `spmi-google-malibu` and `max77779` (`#357`) expose `max77779-battery`, `max77779-charger` and `tcpm-source-psy` power supplies on mainline. A 45 s trace on USB 5 V read `capacity=87%`, `status=Full`, `voltage_now` about `4.334 V`, `current_now` between `-12.5` and `+14 mA`, battery `~27 C`, with `16` valid of `20` thermal zones (`4` unpowered subsystem zones return `-ENODATA`, `#372`). Because USB was connected, that is not a drain measurement; unplugged multi-hour battery drain is `[U]`.
- `[V]` **RTC:** `da9188-rtc` (`#363`) is `rtc0`, reached through the CPM mailbox (`#397`); `wakealarm` works for `s2idle` wake (see [`SUSPEND-PLAN.md`](SUSPEND-PLAN.md)).
- `[V]` **Watchdog:** `google-malibu-wdt` (`200c5000.watchdog`, `#392`) is `nowayout` with a `105 s` suspend reload (details in [`SUSPEND-PLAN.md`](SUSPEND-PLAN.md)); `max77779sp-reboot-mode` (`#364`) exposes `rsbm_raw` for bootloader recovery. `CONFIG_WATCHDOG_SYSFS` is off in the tested kernel, so the timeout files do not appear in sysfs.
- `[U]` `cpufreq` and `devfreq` are absent on mainline (`0` policies, versus `3` policies and `15` devfreq clamps on stock), so the CPUs run at the boot frequency; battery life depends on that.

### Mainline 7.3 follow-up (2026-12-15)

- `[V]` **`upower`, thermals, and settled idle (M/):** under a normal desktop session on USB power, `upower` reported `tcpm-source-psy` and `max77779-charger` online (`battery`: `fully-charged`, `86%`, `4.332 V`, `24.4 C`, `charge_control_end_threshold=100`), `16` active / `4` `-ENODATA` thermal zones, and settled `DPMS=On` idle at `1.09%` CPU (`46/4236` jiffies).
- `[U]` Unplugged multi-hour battery drain and mainline `cpufreq`/`devfreq` remain `[U]`.

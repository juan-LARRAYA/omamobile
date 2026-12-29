<!-- SPDX-License-Identifier: MIT -->
# USB-C and charging plan: spmi_cpm, MAX77779 SPMI, and DWC3/TUSB2E11 (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 `spmi@ebf1000` (`7` MAX77779 child entries unbound in rescue, `/sys/class/power_supply` and `/sys/class/typec` empty) and Stock DLKM-vs-DT compatible mismatch facts hardware-verified; mainline `spmi_cpm`, `pinctrl-google-malibu-lsioe`, `phy-ti-tusb2e11`, `dwc3-google-malibu`, `tcpci_maxim_spmi`, and MAX77779 core+SPMI drivers compiled and schema-verified offline (`status = "disabled"`).** Unlike `cheetah` (`MAX77759` on I2C) and `tegu` (`MAX77779` on I2C), `kodiak` places the `MAX77779` PMIC, charger, fuel gauge, and TCPC behind `spmi_cpm` (`google,malibu-smartdv-spmi` at `0x0ebf1000`), paired with `usb@a200028` (`google,malibu-dwc3`), `usb2_phy` (`google,malibu-usb2-phy`), and `ti,tusb2e11` on `lsioe_i2c3`. The MAX77779 SPMI split, `tusb2e11` DT compat, `max77779sp-reboot-mode`, pinctrl, and CPM thermal drivers are published as draft PRs on `omamobile/linux-omamobile` (`#357`, `#358`, `#364`, `#365`, `#372`, pending human DCO `Signed-off-by:`), while remaining USB2/SPMI/TCPC staging branches compile `ARCH=arm64 LLVM=1 W=1` clean locally.

Goal, in order of value:

1. **Preserve live USB NCM SSH (`172.16.42.1`) across all bring-up steps**: never enable `tcpci_maxim_spmi` (`max77759tcpc-spmi@4`) or role-switch changes without a dead-man rollback (`systemd-run --unit=x-deadman --on-active=90 <undo>`) and watchdog guard, because TCPC port reset drops USB2 until attach negotiation succeeds.
2. **Read-only battery & PMIC telemetry (`spmi_cpm` + `max77779-pmic-spmi` + `max77779-fg-spmi`)**: expose `/sys/class/power_supply/*` (`current_now`, `voltage_now`, `charge_now`) safely without touching USB data switches or charging limits.
3. **Safe charging with thermal backstop (`max77779-charger-spmi`)**: bring up charging at conservative `default_ilim_ua` (500 mA USB2 limit) and JEITA/CPM thermal protection (`malibu_cpm_thermal`).
4. **Type-C role switching, replug recovery, and DP Alt-Mode (`tcpci_maxim_spmi` + `dwc3-google-malibu`)**: validate clean unplug/replug recovery under the `x-deadman` timer before enabling PD, host/OTG mode, or DisplayPort Alt-Mode (`dwc_dptx`).

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu/upstream-tier2-usb2`, `malibu-tier7-spmi-drivers`, `malibu-tier8-defconfig-hardening` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 `spmi@ebf1000` (`spmi_cpm`) and MAX77779 child topology (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live SPMI bus & child count | `/spmi@ebf1000` (`compatible = "google,smartdv-spmi"`) exposes `7` MAX77779 child devices (`8` unbound entries including `spmi-0` with no `driver` symlink); `/sys/class/power_supply` and `/sys/class/typec` are empty in rescue | `D1/live sysfs` (`/sys/bus/spmi/devices/*`, `/sys/class/{power_supply,typec}`) [V] |
| Live SPMI slave nodes | `@1` `max77779sp` (`maxim,max77779sp-spmi`), `@2` `max77779i2cm` (`maxim,max77779i2cm-spmi`), `@3` `max77779chrg` (`maxim,max77779chrg-spmi`), `@4` `max77759tcpc-spmi` (`max77759tcpc-spmi`), `@5` `max77779vimon` (`maxim,max77779vimon-spmi`), `@6` `max77779fg` (`maxim,max77779fg-spmi`), `@f` `max77779pmic` (`maxim,max77779pmic-spmi`, IRQ on `aoss_alert_gpio 0x60 LEVEL_LOW`) | `D1/live DT`, `L/malibu-kodiak.dts` [V] |
| Stock DLKM-vs-DT mismatch | Stock-D1 DLKMs shipped I2C modules (`max77779-charger-i2c.ko`, `max77779-fg-i2c.ko`, `max77779_pmic_i2c.ko`), mismatched against Stock DT SPMI compatibles (`maxim,max77779fg-spmi`, `maxim,max77779chrg-spmi`) | `D1/vendor modules`, `D1/live DT` [V] |
| Mainline MAX77779 SPMI staging | `max77779`, `max77779_charger`, and `max77779_battery` split into core + I2C + SPMI (`devm_regmap_init_spmi_ext()`, `spmi_driver` matching both `maxim,max77779-*-spmi` and stock `maxim,max77779*-spmi` aliases) in [`omamobile/linux-omamobile#357`](https://github.com/omamobile/linux-omamobile/pull/357) (draft); `tcpci_maxim_spmi.c` (`maxim,max77779-tcpc-spmi`) staged locally with `pd-disable`, `sink`/`device` only (`status = "disabled"`) | [`omamobile/linux-omamobile#357`](https://github.com/omamobile/linux-omamobile/pull/357), `L/malibu/upstream-tier2-usb2` [V] |

### 1.2 USB2 DWC3, eUSB2 PHY, `ti,tusb2e11` repeater, and battery baseline (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| USB2 DWC3 & PHY | `usb@a200028` (`google,malibu-dwc3`, `usb-role-switch`) -> `snps,dwc3` (`0xa210000`, `dr_mode = "peripheral"`, `maximum-speed = "high-speed"`, `hsion_sgia 0x17`, `amb_smmu 0x8200`); `usb2_phy@a2b3000` (`google,malibu-usb2-phy`, `usb-role-switch`) | `L/malibu-usb2.dtsi`, `L/malibu-kodiak.dts` (local staging branch) [V] |
| External eUSB2 repeater | `ti,tusb2e11` (`repeater@3e`) on `lsioe_i2c3` (`3a1cd000.i2c`, `tiusb2e11@3E` observed live on `i2c_3a1cd000`, `vdd3v3-supply = <&ldo_19m>`, `pinctrl-google-malibu-lsioe.c`); consolidated onto upstream `drivers/phy/phy-ti-tusb2e11.c` | `D1/live DT`, `L/malibu/upstream-tier2-usb2` (local staging branch) [V] |
| Battery capacity | Li-ion, `charge_full` ~5265 mAh (Stock `B1`); Stock DTs define `batt-id-kohm` curves (`6k`–`10k`) and `fg-aafv` aging rows under `max77779fg@6` | `B1/NOTES.md`, `D1/stock DTB` [V] |

### 1.3 Open unknowns (`[U]`)

1. Exact register behavior of `max77779-fg-spmi` `trust_por` and `rsense` on `kodiak` under mainline `max77779_battery_spmi.c` (`[U]`).
2. Whether `tcpci_maxim_spmi` (`@4`) disconnects live USB2 during `probe()` on `kodiak` before `dwc3-google-malibu` role-switch negotiation completes, and whether `USBSW_CTRL` / `EXT_BST_EN` vendor registers match `cheetah`'s `MAX77759` (`[U]`).
3. Whether `kodiak` uses an external VBUS boost / OVP switch for USB host (`otg`) mode and how `dwc_dptx` coordinates DisplayPort Alt-Mode over `tcpc` (`[U]`).

---

## 2. Design and options

1. **Keep `tcpc` (`max77759tcpc-spmi@4`) `disabled` until `spmi_cpm` + fuel gauge + charger are verified:**
   - Like `cheetah`'s `USB-C-PLAN.md` §2 (`B3` before `B4`), bringing up `spmi_cpm`, `max77779-pmic-spmi`, `max77779-fg-spmi`, and `max77779-charger-spmi` first reads battery telemetry and enforces safe input current limits without touching the USB2 data switch or risking an SSH drop (`[I]`).
2. **Use `maxim,max77779-*-spmi` drivers consolidated with `tegu`'s I2C code (`omamobile/linux-omamobile#357`):**
   - Splitting `max77779`, `max77779_charger`, and `max77779_battery` into shared core + I2C + SPMI (`devm_regmap_init_spmi_ext()`) avoids duplicating register logic between `tegu` (`MAX77779` on I2C) and `kodiak`/`grizzly` (`MAX77779` on SPMI), keeping `tegu`'s I2C path untouched (`cheetah` uses `MAX77759`, not `MAX77779`) (`CONTRIBUTING.md` §6.2) (`[V]`).
3. **Keep `tcpc` sink-only (`pd-disable`, `sink`, `device`) behind the `x-deadman` timer for first TCPC probe:**
   - Do not enable USB PD, host (`otg`) VBUS sourcing, or `dp-encoder` until basic `tcpci_maxim_spmi` attach/detach and USB NCM replug recovery pass under the `x-deadman` timer + hardware watchdog (`[V]`/`[I]`).
4. **Reuse upstream `phy-ti-tusb2e11` for eUSB2 repeater (`repeater@3e`):**
   - `dwc3-google-malibu.c` (`L/malibu/upstream-tier2-usb2`) uses `devm_phy_get("repeater")` with `drivers/phy/phy-ti-tusb2e11.c` (Malibu DT match published in [`omamobile/linux-omamobile#358`](https://github.com/omamobile/linux-omamobile/pull/358), draft) rather than carrying a duplicate misc driver (`[V]`).

---

## 3. What was built (published draft PRs and local staging branches on `linux-omamobile`)

### Kernel (`linux-omamobile`)

| Branch / PR | Subject | Scope |
| --- | --- | --- |
| [`omamobile/linux-omamobile#357`](https://github.com/omamobile/linux-omamobile/pull/357) (`kodiak-max77779-spmi-transport`, draft) | `mfd/power: max77779: split core from I2C and add SPMI transport drivers` | `max77779{,-i2c,-spmi}.c`, `max77779_charger{,_i2c,_spmi}.c`, `max77779_battery{,_i2c,_spmi}.c`, `maxim,max77779{pmic,chrg,fg}-spmi` aliases |
| [`omamobile/linux-omamobile#358`](https://github.com/omamobile/linux-omamobile/pull/358) (`kodiak-shared-driver-compat-and-ufs-export`, draft) | `drivers: add Tensor G6 (Malibu) DT compatible matches and modular UFS helper export` | Includes `phy-ti-tusb2e11` Malibu DT match (`W=1` clean) |
| [`omamobile/linux-omamobile#364`](https://github.com/omamobile/linux-omamobile/pull/364) (`kodiak-s2dos07x02-and-max77779-reboot-mode`, draft) | `power/reset & regulator: add max77779sp-reboot-mode and s2dos07x02 drivers` | Covers `max77779sp@1` reboot-mode child on `spmi@ebf1000` |
| [`omamobile/linux-omamobile#365`](https://github.com/omamobile/linux-omamobile/pull/365) (`kodiak-malibu-pinctrl`, draft) | `pinctrl: google: add Tensor G6 (Malibu) generic pad, GPIO, and IRQ driver` | Covers LSIOE/HSIO pad & IRQ controller used by `lsioe_i2c3` / SPMI |
| [`omamobile/linux-omamobile#372`](https://github.com/omamobile/linux-omamobile/pull/372) (`kodiak-malibu-cpm-thermal`, draft) | `thermal: google: add Tensor G6 (Malibu) CPM thermal sensor driver` | Thermal guard for Gate U3 charging tests |
| `malibu/upstream-tier2-usb2` (local staging branch, not yet published on GitHub) | Malibu USB2, SPMI, LSIOE pinctrl, TUSB2E11, and MAX77779 TCPC | `spmi-google-malibu.c`, `pinctrl-google-malibu-lsioe.c`, `phy-google-usb.c`, `dwc3-google-malibu.c`, `tcpci_maxim_spmi.c`, `malibu-usb2.dtsi` (`status = "disabled"`) |
| `malibu-tier8-defconfig-hardening` (local staging branch, not yet published on GitHub) | Full `defconfig` + `=m`/`=y` + `CONFIG_PM=n` hardening | All USB2/SPMI/MAX77779 targets compile `W=1 KCFLAGS="-Werror"` clean (`0` errors/warnings) |

Not built yet on `linux-omamobile` / `omamobile`: `kodiak`-specific battery step-charging / `batt-id-kohm` DT nodes, `kodiak` USB-C bring-up overlays, and DP Alt-Mode / external OTG boost support.

---

## 4. Risks

- **Loss of USB NCM SSH (`172.16.42.1`) on TCPC probe or replug:** `max77759tcpc-spmi@4` can open the USB2 data switch or drop VBUS valid during port reset, stranding a headless phone without SSH. Always blacklist `tcpci_maxim_spmi` during bring-up and wrap every TCPC test in the generic dead-man form (`systemd-run --unit=x-deadman --on-active=90 <undo>`) + hardware watchdog (`CONTRIBUTING.md` §3.4). `tools/usbc-deadman` is the Pixel 7 Pro's (MAX77759 on I2C) and refuses on kodiak, so `device/cheetah/USB-C-PLAN.md` is a reference for the idea only.
- **Over-current brownout on laptop USB ports:** Without conservative `default_ilim_ua` (500 mA USB 2.0 limit), charging from a default-power host port can trip host VBUS over-current and disconnect USB (`device/cheetah/USB-C-PLAN.md` §2).
- **Unmonitored battery charging / thermal runaway:** Never raise charging current above 500 mA or override float voltage (`fv-max-uv`) before `max77779-fg-spmi`, `malibu_cpm_thermal`, and the userspace charging temperature guard are live (`[I]`).
- **Non-PD OTG VBUS sourcing:** Never enable `power-role = "dual"` or `vbus-supply` before external boost/OVP GPIO wiring (`extbst-ctl` / `in-switch-gpio` equivalent) is verified from Stock DTs (`[I]`).

---

## 5. Gated runbook

Ask the human before any flash, reboot, charger write, or TCPC test (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate U0 — Read-only Stock D1 SPMI, DT, and DLKM baseline (completed on D1)

- **Commands:** Read-only sysfs/DT/block inspection (writes nothing): `ls -l /sys/bus/spmi/devices/*/driver /sys/class/power_supply/ /sys/class/typec/`, `ls /sys/firmware/devicetree/base/spmi@ebf1000/ /sys/firmware/devicetree/base/*i2c*3a1cd000*/`, `cat /sys/class/udc/*/state /sys/class/udc/*/current_speed`, and `cat /sys/block/sd*/ro`.
- **Expect/Pass:** `7` MAX77779 child nodes under `spmi@ebf1000` (unbound in rescue), `tiusb2e11@3E` on `3a1cd000.i2c`, `/sys/class/power_supply` and `/sys/class/typec` empty, `sda..sde/ro == 1`.
- **Stop if:** Any UFS disk/partition has `ro != 1`.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate U1 — Offline Tier 2/7/8 compile, `dt_binding_check`, and `CHECK_DTBS` (completed)

- **Commands:** Build local staging branch `malibu-tier8-defconfig-hardening` (not yet published on GitHub) with `ARCH=arm64 LLVM=1 W=1 KCFLAGS="-Werror"` covering `spmi-google-malibu.o`, `pinctrl-google-malibu-lsioe.o`, `phy-ti-tusb2e11.o`, `phy-google-usb.o`, `dwc3-google-malibu.o`, `tcpci_maxim_spmi.o`, and `max77779{,_charger,_battery}{,_spmi}.o`, plus `dt_binding_check` and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`.
- **Expect/Pass:** `0` compiler/schema warnings; `spmi_cpm`, `max77779*`, `tcpc`, and `eusb2_repeater` remain `status = "disabled"`.
- **Stop if:** Any `W=1` warning or DT schema failure.
- **Rollback:** Fix branch commit before hardware testing.
- **Risk:** None.

### Gate U2 — Read-only `spmi_cpm` + `max77779-pmic-spmi` + `max77779-fg-spmi` telemetry (`tcpc` disabled)

- **Commands:** On Slot B with a bring-up overlay enabling `spmi_cpm`, `max77779_pmic`, and `max77779_fg` (`tcpc` and `max77779_charger` disabled/blacklisted; `--watchdog` + `/dev/kmsg` streaming): `modprobe spmi-google-malibu max77779-spmi max77779_battery_spmi`, inspect `/sys/class/power_supply/*/{voltage_now,current_now,current_avg,charge_now,capacity,temp}`.
- **Expect/Pass:** `spmi-0` enumerates `0-01..0-0f`, `max77779-pmic` claims `aoss_alert_gpio 0x60`, and fuel gauge reports plausible voltage/current/capacity without affecting USB NCM SSH.
- **Stop if:** SPMI bus timeout, IRQ storm on `aoss_alert_gpio 0x60`, or USB drop.
- **Rollback:** Reboot without overlay (`spmi_cpm` `status = "disabled"`).
- **Risk:** Low-medium.

### Gate U3 — Safe `max77779-charger-spmi` (`default_ilim_ua=500000`) + thermal guard (charger half of `POWER-PLAN` Gate P3)

- **Commands:** Executing the charger half of [`POWER-PLAN.md` Gate P3](POWER-PLAN.md#gate-p3--tcpci_maxim_spmi--max77779-charger-under-usb-dead-man-switch) first with `malibu_cpm_thermal` and `max77779-fg-spmi` active (`tcpc` still disabled): load `max77779_charger_spmi` with conservative 500 mA input limit (`default_ilim_ua=500000`), verify `CHG_CNFG_00` / `INPUT_OK` / `ONLINE` sysfs, and confirm USB NCM SSH remains stable and current stays <= 500 mA.
- **Expect/Pass:** Charger probes cleanly, respects 500 mA USB2 limit and `CHARGE_BEHAVIOUR_INHIBIT_CHARGE` toggle, zero host brownouts.
- **Stop if:** Host port over-current, thermal warning, or unexpected register reset.
- **Rollback:** Unload `max77779_charger_spmi` / reboot without overlay.
- **Risk:** Medium.

### Gate U4 — Dead-man-guarded `tcpci_maxim_spmi` (`max77759tcpc-spmi@4`) & replug test (TCPC half of `POWER-PLAN` Gate P3)

- **Commands:** Complete [`POWER-PLAN.md` Gate P3](POWER-PLAN.md#gate-p3--tcpci_maxim_spmi--max77779-charger-under-usb-dead-man-switch) under the generic dead-man form (`systemd-run --unit=x-deadman --on-active=90 sh -c 'echo "blacklist tcpci_maxim_spmi" > /etc/modprobe.d/x-deadman.conf; systemctl reboot'`, which blacklists the TCPC driver and reboots into Slot B without the overlay; hardware watchdog armed, `tcpc` sink/device `pd-disable`): enable `max77759tcpc-spmi@4` + `dwc3-google-malibu` role switch, observe brief USB re-enumeration, verify a fresh SSH login (`tools/phone-ssh --fresh`) reconnects, stop the timer (`systemctl stop x-deadman.timer`), then run one physical unplug/replug test under a new 120 s timer (`--on-active=120`) and confirm over a fresh login that the link dropped and came back before stopping it.
- **Expect/Pass:** `/sys/class/typec/port0` appears (`sink` / `device`), USB NCM SSH recovers automatically across probe and unplug/replug.
- **Stop if:** The dead-man timer fires or the watchdog resets the phone (USB2 switch stuck open).
- **Rollback:** The `x-deadman` timer's reboot into Slot B without the overlay (`tcpc` disabled), then the hardware watchdog reset if even that fails. Not run on kodiak yet `[U]`.
- **Risk:** Medium-high (can sever USB SSH; never run without the dead-man timer + watchdog).

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Read-only sysfs/DT checks (`/sys/bus/spmi/devices/*`, `/sys/class/{power_supply,typec}` — writes nothing): `spmi@ebf1000` (`google,smartdv-spmi`) exposed `7` unbound MAX77779 SPMI children (`max77779sp@1`, `max77779i2cm@2`, `max77779chrg@3`, `max77759tcpc-spmi@4`, `max77779vimon@5`, `max77779fg@6`, `max77779pmic@f`), `/sys/class/power_supply` and `/sys/class/typec` empty, and `tiusb2e11@3E` on `3a1cd000.i2c`.
  - Audited Stock DLKMs (`max77779-charger-i2c.ko`, `max77779-fg-i2c.ko`, `max77779_pmic_i2c.ko`) and confirmed the I2C-vs-SPMI compatible mismatch.
- **2026-12-05 (Offline compile & schema check on local staging branch `malibu-tier8-defconfig-hardening`, not yet published on GitHub):**
  - All Tier 2 and Tier 7–8 SPMI, USB2, TUSB2E11, DWC3, TCPC, and MAX77779 drivers, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Does `max77779_battery_spmi` require `kodiak`-specific `batt-id-kohm` / `fg-aafv` DT properties to avoid resetting the bootloader's fuel-gauge capacity estimate (`RepCap`)?
2. Does `max77759tcpc-spmi@4` on `malibu` need an explicit `USBSW_CTRL` (`0x93`) connect write in `tcpci_maxim_spmi.c` on attach (as `cheetah`'s `MAX77759` did) to survive USB unplug/replug?
3. Which pins/rails control USB-C DP Alt-Mode SBU orientation and external OTG VBUS boost on `kodiak` once `pd-disable` is lifted?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (author sign-off pending).

- `[V]` **USB2 gadget across `s2idle` (M/):** `dwc3-google-malibu` (`a200028.usb`) with `phy-ti-tusb2e11` preserves the USB2 NCM gadget (`172.16.42.1`) across `79+` `s2idle` cycles, cleanly exiting the repeater PHY on suspend and re-enumerating after wake without UDC hangs.
- `[V]` **SPMI PMIC/battery and reboot-mode:** `spmi-google-malibu` + `max77779` expose `max77779-battery`, `max77779-charger`, and `tcpm-source-psy` (see [`POWER-PLAN.md`](POWER-PLAN.md)), and `max77779sp-reboot-mode` (`0-01`) exposes `rsbm_raw` for bootloader recovery.
- `[C]` **Draft PRs:** `omamobile/linux-omamobile#395` (`dwc3-google-malibu` + system sleep PM), `#357` (`max77779` SPMI), `#358` (`tusb2e11` DT match), `#364` (`max77779sp-reboot-mode`), and `#396` (`lsioe_pinctrl` PM); unmerged, human DCO pending.
- `[U]` `tcpci_maxim_spmi` (`max77759tcpc-spmi@4`) role switching, USB-C unplug/replug under TCPM, USB PD, and DP Alt-Mode remain `[U]` on `M/`.

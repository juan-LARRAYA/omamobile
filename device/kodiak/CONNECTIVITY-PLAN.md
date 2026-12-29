<!-- SPDX-License-Identifier: MIT -->
# Connectivity plan: BCM4390 Wi-Fi 7, Bluetooth, ST21NFC, U100 UWB, and GNSS roadmap (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 Wi-Fi (`49de08c.pcie` / `bcmdhd4390`), Bluetooth (`da24000.uart` / `hci0`), NFC (`st21nfc@8`), and UWB (`samsung,u100`) sysfs/DT/netdev facts hardware-verified; mainline Tier 5–7 bindings and disabled DTS nodes compiled and schema-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue on Slot B with all `108` UFS disk/partition nodes `ro=1`, `49de08c.pcie` (`0001:00:00.0`, separate from modem `49de024.pcie`) loads `bcmdhd4390` (`wlan0`, `wlan1`, `wondertap0`, `aware_nmi0`) without a `device/driver` sysfs link and with regdom `00`; `da24000.uart/tty/ttyS1` binds `hci0` (`BlueZ 5.88`); `3a1cd000.i2c` hosts `st21nfc@8` (`st,st21nfc`); and `da2a000.spi` hosts `u100@0` (`samsung,u100`). Offline on `linux-omamobile` local staging branches (not yet published on GitHub: `malibu-tier5-peripherals`, `malibu-tier6-soc-complete`, and `malibu-tier7-spmi-drivers`), the reconciled bindings, `st-nci` / `i2c-designware` / `spi-dw-mmio` compatible updates, and disabled DTS nodes passed `ARCH=arm64 LLVM=1 W=1`, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Preserve NV/calibration integrity (`ro=1`)** across `persist`, `mfg_data`, `nvdata`, `nvram`, and `devinfo` before any radio or UWB/NFC calibration read.
2. **Wi-Fi 7 (`brcmfmac` / BCM4390 on `49de08c.pcie`)**: bring up `pcie1` (`49de08c.pcie`) independently of modem `pcie0` (`49de024.pcie`), extract firmware via `tools/extract-vendor-firmware -d kodiak` (added in `#1281`), and resolve interface-selection / regdom behavior cleanly.
3. **Bluetooth (`hci0` on `da24000.uart`)**: verify `hci_bcm` + GPIO power sequencing (`gpiochip4` `aoss` / `gpiochip9` `da9188-vgpio`) without mutating GPIOs unexpectedly.
4. **NFC (`st21nfc@8` on `3a1cd000.i2c`) & UWB (`samsung,u100` on `da2a000.spi`)**: validate read-only bus probing and calibration guards (`uwb_cal` absent in Stock-D1 GPT).
5. **GNSS roadmap**: identify Stock DT / firmware / chroot boundaries before writing GNSS kernel patches.

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier5-peripherals`, `malibu-tier6-soc-complete`, `malibu-tier7-spmi-drivers` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 BCM4390 Wi-Fi 7 on `49de08c.pcie` (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| PCIe root port & endpoint | `0001:00:00.0`, platform `49de08c.pcie` (`compatible = "google,malibu-pcie"`, driver `google-pcie`), PCI ID `1AE0:C001` (`pcieport`); child `49de08c.pcie:pci@0:wifi@0` (`compatible = "pci14e4,4390", "pci14e4,4383", "pciclass,0280", "android,bcmdhd_wlan"`, driver `dhd-google`, PCI ID `14e4:4438`, subsystem `14e4:4390`) | `D1/live DT`, `D1/live sysfs` (`lspci -nn`), `BRINGUP-NOTES.md` [V] |
| Isolation from modem PCIe | Wi-Fi sits on `pcie1` (`49de08c.pcie`, `0001:00:00.0`), completely separate from modem `pcie0` (`49de024.pcie`, `0000:00:00.0`) | `D1/live sysfs` [V] |
| Live netdevs & phy | `phy#0` (`dhdpcie`, `31.00 dBm` cap) exposes `wlan0` (managed, `2412 MHz` `20 MHz`, `operstate = DORMANT`), `wlan1` (managed), `wondertap0` (radiotap monitor), and `aware_nmi0` (managed) | `D1/netdev` (`ip -d link show`, `iw dev`) [V] |
| Missing sysfs driver symlink & regdom | Neither `/sys/class/net/wlan0/device/driver` nor `/sys/class/ieee80211/phy0/device/driver` exists on `bcmdhd4390`, and `iw reg get` defaults to `00` (unconfigured world regdom); auxiliary `wondertap0`/`aware_nmi0` must be ignored when selecting the primary managed interface (`wlan0`) | `D1/live sysfs` (`readlink -f`), `D1/netdev` (`iw reg get`) [V] |
| AoC coexistence check | `aoc_core` loaded alongside `da9188-rtc` and `cpm_irq` with `aoc_alsa_dev` excluded in rescue | `D1/procfs` (`lsmod`), `D1/BRINGUP-NOTES.md` [V] |
| Mainline Wi-Fi staging | `brcm,bcm4329-fmac.yaml` (`pci14e4,4390` / `pci14e4,4438`), `google,malibu-pcie.yaml`, `google,malibu-pcie-phy.yaml`, disabled `pcie_phy`/`pcie1` in `malibu.dtsi`, disabled `wifi@0,0` in `malibu-kodiak.dts` | `L/malibu-tier5-peripherals` (local staging branch) [V] |

### 1.2 Bluetooth (`hci0` on `da24000.uart`) (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live UART & HCI state | `hci0` bound via `da24000.uart/tty/ttyS1` (`btattach -B /dev/ttyS1 -P bcm` + `brcm/BCM.hcd`), `BlueZ 5.88`, flags `powered ssp br/edr le secure-conn cis-central cis-peripheral iso-broadcaster sync-receiver` | `D1/live sysfs`, `D1/BRINGUP-NOTES.md` [V] |
| GPIO power controllers | `gpioinfo` (read-only) inspects `aoss` (`/dev/gpiochip4`, `123` lines: `device-wakeup = 41`, `regon-ff = 27`, `host-wakeup = 42`) and `da9188-vgpio` (`/dev/gpiochip9`, `32` lines: `shutdown = 19`, `bt-ble-dbo-le = 20`) without changing line values; `BRINGUP-NOTES.md` documents the bring-up power sequence | `D1/live sysfs` (`gpioinfo`), `D1/BRINGUP-NOTES.md` [V] |
| Mainline BT staging | `snps-dw-apb-uart.yaml` (`google,malibu-uart`), `brcm,bluetooth.yaml` (`brcm,bcm4390-bt`), disabled `aoss_pg_uart0` in `malibu.dtsi`, disabled `bluetooth` (`brcm,bcm4390-bt`, `brcm,bcm4389-bt`) in `malibu-kodiak.dts` | `L/malibu-tier5-peripherals` (local staging branch) [V] |

### 1.3 NFC (`st21nfc@8` on `3a1cd000.i2c`) (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live DT & I2C bus | `i2c@3a1cd000` (`compatible = "google,i2c-mbu"`, driver `i2c_designware`, `status = "okay"`) hosts child `st21nfc@8` (`compatible = "st,st21nfc"`, `status = "ok"`); no `st54j` DT node or IIO sensor nodes active in rescue | `D1/live DT`, `D1/live sysfs` [V] |
| Mainline NFC & I2C staging | `st,st-nci.yaml` (`st,st21nfc`), `drivers/nfc/st-nci/i2c.c` (`st,st21nfc` OF match), `snps,designware-i2c.yaml` + `i2c-designware-platdrv.c` (`google,i2c-mbu`), and disabled `st21nfc@8` (`"st,st21nfc", "st,st54j-i2c", "st,st21nfcc-i2c"`) in `malibu-kodiak.dts` | `L/malibu-tier6-soc-complete`, `L/malibu-tier7-spmi-drivers` (local staging branches) [V] |

### 1.4 UWB (`samsung,u100` on `da2a000.spi`) (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live DT & SPI bus | `spi@da2a000` (`compatible = "google,spi"`, driver `dw_spi_mmio`, `status = "okay"`) hosts `u100@0` (`compatible = "samsung,u100"`, `status = "okay"`); `/sys/bus/spi/drivers/u100` registered | `D1/live DT`, `D1/live sysfs` [V] |
| UWB calibration & GPT guard | Read-only `/sys/class/block/sd*/uevent` (`PARTNAME=`) and `/sys/class/block/sd*/ro` checks verified `5/5` NV/cal bridge partitions (`devinfo`, `mfg_data`, `nvdata`, `nvram`, `persist`) at `ro = 1`; no `uwb_cal` partition exists in Stock-D1 GPT | `D1/live sysfs` (`/sys/class/block/sd*/{uevent,ro}`) [V] |
| Mainline UWB & SPI staging | `samsung,u100.yaml`, `google,malibu-spi.yaml` (`google,spi`), `spi-dw-mmio.c` (`google,spi` + `google,malibu-spi` via `dw_spi_pssi_init`), disabled `aoss_pg_spi0` (`google,spi`) in `malibu.dtsi`, disabled `u100@0` (`samsung,u100`) in `malibu-kodiak.dts` | `L/malibu-tier5-peripherals`, `L/malibu-tier7-spmi-drivers` (local staging branches) [V] |

### 1.5 GNSS roadmap (`D1/`, `cheetah` reference)

| What | Value | Evidence |
| --- | --- | --- |
| Rescue baseline | No GNSS character/serial device or `lhd`/`gpsd` service was active in Stock-D1 rescue captures | `D1/live sysfs`, `D1/devfs` [V] |
| Expected Pixel pattern | On `cheetah`, Broadcom GNSS uses an SPI/UART kernel transport plus Google's extracted GNSS binaries in a restricted chroot (`omamobile-gnss` behind GeoClue), fed from `tools/extract-vendor-chroot` (`gnss` profile; `extract-vendor-firmware -d kodiak` was added in `#1281` for non-chroot firmware) | `device/cheetah/GNSS-PLAN.md`, `omamobile#1281` [I — DT node, clocks, rails, and chip ID on `kodiak` not yet captured] |

---

## 2. Design and options

1. **Keep Wi-Fi `pcie1` (`49de08c.pcie`) decoupled from modem `pcie0` (`49de024.pcie`):**
   - Because `pcie1` and `pcie0` are separate `google,malibu-pcie` root ports, bringing up `pcie1` + `brcmfmac` first avoids coupling Wi-Fi bring-up to MediaTek `a900a` power/boot risks. Upstream `omamobile-shell` already prefers the managed primary Wi-Fi interface over auxiliary interfaces (`0721bb6b`), which protects against `wondertap0` and `aware_nmi0` interfering with `wlan0` / `wlan1`.
2. **Use mainline `brcmfmac`, `hci_bcm`, and `st-nci` instead of out-of-tree Android drivers:**
   - `bcmdhd4390` lacks standard `device/driver` sysfs symlinks and binds Android-specific `wondertap0`/`aware_nmi0` netdevs. On mainline `linux-omamobile`, target `brcmfmac` (`pci14e4,4390` / `pci14e4,4438`) with `pcie-google-malibu`, `hci_bcm` on `da24000.uart` (with explicit `aoss` / `da9188-vgpio` pins), and `st-nci` (`st,st21nfc`) on `3a1cd000.i2c` (`google,i2c-mbu`).
3. **Treat `uwb_cal` absence gracefully and keep all calibration partitions `ro=1`:**
   - `kodiak`'s Stock-D1 GPT lacks a standalone `uwb_cal` partition; calibration lives within the guarded `persist`/`mfg_data`/`nvdata`/`nvram` set (`5/5 ro=1`). Read calibration exclusively through read-only `debugfs`/copies (`CONTRIBUTING.md` §3.3).
4. **Defer GNSS driver/DTS work until Stock DT node & firmware capture:**
   - Do not guess GNSS SPI/UART bus indices or Broadcom vs Qualcomm silicon from `cheetah`; capture `/sys/firmware/devicetree/base` GNSS entries and inspect extracted GNSS chroot/firmware manifests (`tools/extract-vendor-chroot` / `tools/extract-vendor-firmware -d kodiak`) first.

---

## 3. What was built (local staging branches on `linux-omamobile`, not yet published on GitHub)

| Local staging branch | Subject | Scope |
| --- | --- | --- |
| `malibu-tier5-peripherals` (not yet published) | Tier 5 bus, PCIe, Wi-Fi, BT, NFC, and UWB bindings + disabled DTS | `google,malibu-pcie*.yaml`, `snps-dw-apb-uart.yaml`, `google,malibu-spi.yaml`, `brcm,bcm4329-fmac.yaml`, `brcm,bluetooth.yaml`, `samsung,u100.yaml`, disabled `pcie1`, `aoss_pg_uart0`, `aoss_pg_spi0`, `lsioe_i2c0`, `wifi@0,0`, `bluetooth`, `u100@0` |
| `malibu-tier6-soc-complete` (not yet published) | Reconcile `st,st21nfc` binding, driver, and disabled DTS | `st,st-nci.yaml`, `drivers/nfc/st-nci/i2c.c`, `st21nfc@8` in `malibu-kodiak.dts` |
| `malibu-tier7-spmi-drivers` (not yet published) | Reconcile `google,i2c-mbu` and `google,spi` drivers + DTS | `i2c-designware-platdrv.c`, `spi-dw-mmio.c`, `aoss_pg_spi0` (`google,spi`), `lsioe_i2c0` (`google,i2c-mbu`) |

Checks (local staging branch `malibu-tier7-spmi-drivers`, offline): `i2c-designware-platdrv.o`, `spi-dw-mmio.o`, `st-nci/i2c.o`, `hci_bcm.o`, `brcmfmac/pcie.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (pending human DCO `Signed-off-by:`).

---

## 4. Risks

- **PCIe SError on unpowered `49de08c.pcie`:** Reading PCIe ELBI/BAR space while the `pcie_phy` is isolated or powered off triggers a synchronous SoC abort (SError). Never access PCIe registers with `devmem`.
- **PCIe DMA / IOMMU confinement (`brcmfmac`):** Broadcom PCIe Wi-Fi requires clean SMMU / reserved-memory DMA mapping; misconfigured DMA or missing `pcie_phy` teardown can hang shutdown or corrupt memory.
- **Unintended GPIO toggles on `gpiochip4` / `gpiochip9`:** Toggling `aoss` or `da9188-vgpio` lines outside verified `hci_bcm` power sequences can affect co-located rails or wedge Bluetooth UART wake.
- **Calibration partition integrity (`ro=1`):** Never mount or write `persist`, `mfg_data`, `nvdata`, `nvram`, or `devinfo`; keep regdom enforcement (`regdom 00` refused for transmit/AP until a valid country regulatory domain is set) active.

---

## 5. Gated runbook

Ask the human before any flash, reboot, or radio bring-up step (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate C0 — Read-only Wi-Fi, BT, NFC, UWB, and `ro=1` baseline (completed on D1)

- **Commands:** Read-only network, HCI, GPIO, DT, and block inspection (writes nothing and toggles no GPIOs): `ip -d link show`, `iw dev`, `iw reg get`, `readlink -f /sys/class/net/wlan0/device/driver`, `lsmod | grep aoc`, `hciconfig -a`, `bluetoothctl show`, `ls -l /sys/class/tty/ttyS1/device /dev/gpiochip* /sys/bus/spi/drivers/u100`, `gpioinfo gpiochip4 gpiochip9`, `grep '^PARTNAME=' /sys/class/block/sd*/uevent`, and `cat /sys/class/block/sd*/ro /sys/block/sd*/ro`.
- **Expect/Pass:** `49de08c.pcie` (`14e4:4438` `bcmdhd4390` `wlan0`/`wlan1`/`wondertap0`/`aware_nmi0`), `hci0` via `da24000.uart` (`gpiochip4` + `gpiochip9` inspected read-only), `st21nfc@8` in DT, `u100@0` (`samsung,u100`) on `da2a000.spi`, `5/5` NV partitions `ro=1`, `sda..sde/ro == 1`.
- **Stop if:** Any UFS disk/partition has `ro != 1` or unexpected bus errors appear in `dmesg`.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate C1 — Offline compile, `dt_binding_check`, and `CHECK_DTBS` (completed)

- **Commands:** Build local staging branch `malibu-tier7-spmi-drivers` (not yet published on GitHub) with `ARCH=arm64 LLVM=1 W=1 KCFLAGS="-Werror"`, `i2c-designware-platdrv.o`, `spi-dw-mmio.o`, `st-nci/i2c.o`, `hci_bcm.o`, `brcmfmac/pcie.o`, `dt_binding_check`, and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`.
- **Expect/Pass:** `0` errors, `0` warnings; `pcie1`, `aoss_pg_uart0`, `aoss_pg_spi0`, `lsioe_i2c0`, `wifi@0,0`, `bluetooth`, `st21nfc@8`, and `u100@0` stay `status = "disabled"`.
- **Stop if:** Any `W=1` warning or DT schema failure.
- **Rollback:** Fix branch commit before hardware testing.
- **Risk:** None.

### Gate C2 — `3a1cd000.i2c` (`st21nfc@8`) & `da2a000.spi` (`u100@0`) read-only bus probe

- **Commands:** RAM-boot Slot B with an overlay enabling `lsioe_i2c0` + `st21nfc@8` (or `aoss_pg_spi0` + `u100@0`), drivers blacklisted at boot; stream `/dev/kmsg`, `modprobe` one driver per boot under `--watchdog`, read `/sys/bus/i2c/devices/*/driver` and `/sys/bus/spi/devices/*/driver` (do not run `i2cdetect`, which issues quick-write probes on the bus shared with `cs40l27b@43`), and check `ro=1`.
- **Expect/Pass:** `i2c_designware` (`google,i2c-mbu`) probes `3a1cd000.i2c` and `st-nci` binds `0x08` without NACK storms; `dw_spi_mmio` (`google,spi`) probes `da2a000.spi` cleanly.
- **Stop if:** I2C/SPI controller timeout, IRQ storm, or `ro != 1`.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Low-medium.

### Gate C3 — `da24000.uart` Bluetooth (`hci0`) & `49de08c.pcie` Wi-Fi (`pcie1`) bring-up

- **Commands:** Confirm `pcie1` (`49de08c.pcie`) DMA is confined via `&amb_smmu` (`iommu-map = <0x100 &amb_smmu 0x8308 1>` in the Malibu DTS, preventing unrestricted DMA before `wifi@0,0` runs vendor firmware). After `pcie-google-malibu` host driver is staged on mainline (`status = "disabled"` -> overlay, module blacklisted at boot) and firmware is extracted via `tools/extract-vendor-firmware -d kodiak`, test `da24000.uart` + `hci_bcm` in one boot and `pcie1` (`49de08c.pcie`) + `brcmfmac` in a separate boot with `/dev/kmsg` streaming and `--watchdog`.
- **Expect/Pass:** `hci0` registers (`BlueZ` scan succeeds) without GPIO faults; `pcie1` trains link cleanly (`49de024.pcie` untouched), `brcmfmac` loads firmware and brings up `wlan0` with valid regulatory domain and `device/driver` sysfs link.
- **Stop if:** PCIe SError, link training failure, SMMU fault, or USB NCM disconnect.
- **Rollback:** Reboot without overlay.
- **Risk:** Medium-high (first mainline PCIe1 power-on on `kodiak`).

### Gate C4 — GNSS stock capture & chroot scoping

- **Commands:** Read-only inspect Stock `/sys/firmware/devicetree/base` for GNSS nodes (`bcm4775`/`gnss`/`gps` or AoC GNSS) and inspect extracted firmware manifests from `tools/extract-vendor-firmware -d kodiak`.
- **Expect/Pass:** Exact GNSS bus, compatible string, clocks, regulators, and firmware files documented before writing any kernel patch.
- **Stop if:** Ambiguous rail constraints or unverified firmware redistribution assumptions.
- **Rollback:** None (read-only).
- **Risk:** None.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Wi-Fi (read-only `ip -d link show`, `iw dev`, `iw reg get`, `readlink -f /sys/class/net/wlan0/device/driver` — writes nothing): `49de08c.pcie` (`1AE0:C001`) -> `49de08c.pcie:pci@0:wifi@0` (`14e4:4438`, subsystem `14e4:4390`, `bcmdhd4390`), interfaces `wlan0`, `wlan1`, `wondertap0`, `aware_nmi0`, missing `device/driver` symlink, regdom `00`, `aoc_core` loaded alongside `da9188-rtc` and `cpm_irq`.
  - Bluetooth (read-only `hciconfig -a`, `bluetoothctl show`, `gpioinfo gpiochip4 gpiochip9` — writes/toggles nothing): `da24000.uart/tty/ttyS1` -> `hci0` (`BlueZ 5.88`, `powered ssp br/edr le secure-conn cis-central cis-peripheral iso-broadcaster sync-receiver`), `/dev/gpiochip4` (123 lines), `/dev/gpiochip9` (32 lines).
  - NFC & UWB (read-only DT/sysfs checks — writes nothing): `3a1cd000.i2c` hosts `st21nfc@8` (`st,st21nfc`); `da2a000.spi` hosts `u100@0` (`samsung,u100`); `5/5` NV/cal partitions (`devinfo`, `mfg_data`, `nvdata`, `nvram`, `persist`) `ro = 1`, `uwb_cal` absent in Stock-D1 GPT.
- **2026-12-05 (Offline compile & schema check on local staging branch `malibu-tier7-spmi-drivers`, not yet published on GitHub):**
  - `i2c-designware-platdrv.o`, `spi-dw-mmio.o`, `st-nci/i2c.o`, `hci_bcm.o`, `brcmfmac/pcie.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` passed with `0` code warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Which `pcie-google-malibu` host controller driver sequences (`phy` init, PERST/CLKREQ GPIOs, ATU, MSI) cleanly train `49de08c.pcie` (`pcie1`) under mainline `linux-omamobile`, and what regulatory/NVRAM files does mainline `brcmfmac` expect for `pci14e4,4390` (`14e4:4438`)?
2. Which exact `samsung,u100` UWB kernel driver and userspace UCI daemon interface cleanly without touching `persist` or `mfg_data` read-write?
3. What exact GNSS hardware node, bus (`spi` vs `uart` vs `aoc`), and firmware/daemon stack does `kodiak` expose in its full stock DT and vendor partition?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (author sign-off pending).

### M1. BCM4390 Wi-Fi (`brcmfmac`, `49de08c.pcie`)

- `[V]` **Link and driver (M/):** the Malibu root port (`1ae0:c001`, `google-malibu-pcie`) trains Gen3 x1 (`8.0 GT/s`) and enumerates the endpoint `14e4:4438` (chip id `0x4390`). `brcmfmac` plus `brcmfmac-wcc` create `wlan0`; `iw` and `nl80211` scans return networks on `2412/2437/2462 MHz`. Firmware, `nvram` and `clm_blob` come from the phone's own vendor partition (`tools/extract-vendor-firmware -d kodiak`) and are not redistributed.
- `[C]` **DMA confinement:** the Malibu DTS routes the endpoint through `&amb_smmu` (`iommu-map`). `[U]` Not yet read on the phone: the endpoint's `iommu_group` link (`/sys/bus/pci/devices/0001:01:00.0/iommu_group`) has not been recorded, so confinement stays unproven until that link is read.
- `[V]` **Coexistence with Bluetooth:** BCM4390 Wi-Fi and Bluetooth share `WL_REG_ON` (`hsios_ufs_gpio` line 10), so the regulator is reference-counted (`wlan-reg-on`). Loading `hci_uart` while `brcmfmac` is still downloading firmware can make Bluetooth patchram fail with `0xfc4c` `-110`; the Bluetooth driver paces the patchram chunks and retries (see M2).
- `[V]` **Across `s2idle`:** the PCIe endpoint goes to D3cold and `wlan0` comes back after every wake (`13` of `13` wakes in a `19.5 min` loop of `75 s` RTC sleeps, `0` suspend failures). Cold firmware reprobe after resume takes `~2.0–2.2 s` before `wlan0` is registered (`brcmf_pcie_exit()` returns `-EBUSY` if re-suspended before registration completes, so rapid dark-resume re-sleep waits for `wlan0`), and the interface index changes on resume, so anything bound to `wlan0` must re-resolve it. With a non-blocking single-frequency `iw` pre-scan and cached-lease `ip -4 addr replace`, `10` of `10` wakes reconnected (`~0.3 s` median DHCP in an initial loop, improved to `6.82 s` median association and `0.13 s` median DHCP across `4` interactive wakes, `0` retries, `0` escan timeouts). Whether the reconnect step belongs in the kernel driver or stays in userspace is `[U]`.
- `[C]` **Kernel patches:** draft PRs `omamobile/linux-omamobile#390` (`brcmfmac` BCM4390/D3/escan) and `#367` (`google-malibu-pcie` + `pcie1` `s2idle` PM fixes), unmerged, author sign-off pending.

### M2. BCM4390B1 Bluetooth (`da24000` UART, `hci_bcm`, `btbcm`)

- `[V]` **Attach:** `da24000.serial` (`base_baud` 2.4 MHz) binds `serial0-0` to `hci_uart_bcm` and registers `hci0` (`BCM: chip id 200`, `BCM4390B1 002.002.008`). The patchram is the vendor `.hcd` loaded as `brcm/BCM4390B1.google,malibu-kodiak.hcd`; the subver table in `btbcm.c` needs the `0x4208` entry.
- `[V]` **Power sequencing:** the controller needs the "regon-ff" latch pulses (`~4.3 ms` pulse, `~8.6 ms` gap, `20-30 ms` settle), `WL_REG_ON` held, a `30 ms` power-on delay and no early baud-rate change; holding RTS asserted while powering on starves the first `HCI_OP_RESET` (`0x0c03` timeout).
- `[V]` **`sco_routing` (HFP voice over HCI):** reading the Broadcom `Read_SCO_PCM_Int_Param` vendor command (`0x3f 0x001d`) over a raw HCI socket returns routing byte `1` (HCI) on the live phone, and resumes leave it at `1` with no TX timeouts. The write path (`0x3f 0x001c`) only runs when the byte is not `1` and was not exercised in that run. BlueZ systems that ship without `hcitool` need the raw-socket path.
- `[V]` **Across `s2idle`:** `hci0` stayed `Powered` through `14` `s2idle` cycles in one session. An earlier build hit `Opcode 0x0c03 failed: -110` on `bluetoothctl power on` after wake.
- `[U]` Manual A2DP playback and HFP mic capture worked on paired Bluetooth headphones; automatic headset reconnect across `s2idle` wake has not been verified (`[U]`). Draft PRs: `omamobile/linux-omamobile#385` (`serial: 8250_dw`) and `#386` (`hci_bcm`/`btbcm`).

### Mainline 7.3 follow-up (2026-12-15)

- `[V]` **BT 192 MHz `8250_dw` / `hci_uart` + `s2idle` (M/):** syncing `malibu-aoss-uart0` (`38.4 MHz` pre-AoC -> `192 MHz` post-AoC, `base_baud=12000000`) in `8250_dw` + `hci_uart` brought up `hci0` on Attempt 0 (`0` reloads, `0` `0xfc4c`/`0x1001`/`-110` errors), resolved `bluetoothctl power off` -> `power on` (`0` `0x2039`/`-84` errors), and preserved BT power toggling after `3` completed `s2idle` wakes (`suspend_stats=3/1` including 1 tight `-EBUSY` retry).
- `[V]` **`wlan0` post-`s2idle` DNS settle (M/):** under a normal desktop session, `wlan0` HTTPS (`200` pre-sleep) failed DNS immediately on wake (`t=0s`, `curl (6)`), stepped through NetworkManager states `20 -> 30 -> 50 -> 70`, and reached `100 (connected)` with `systemd-resolved` DNS and HTTPS `200` at `t=11s`.
- `[V]` **A900A GNSS NMEA `/dev/gnss0`, L3 `s2idle`, and NFC (M/):** on `davidsilvasmith/linux-omamobile` branch `kodiak-t7xx-gnss-cldma4-c406` at commit `fa88caa7c6e5` (stacked on `5dbdf456a977` for `kodiak-gnss-timesync.dtso` and `mediatek,timesync.yaml`), modular `mtk_t7xx` `WWAN_PORT_NMEA` (`wwan_port_register_gnss`) + `mediatek,timesync` overlay exposed `/dev/gnss0` (`type=NMEA`) and `/dev/gps_sync_eintcnt` and toggled `a900a_gnss_ctrl` CLDMA4 (`acc=1 late=1 irq_id=7`), while `a900a` L3 (`wwan0mipc0`, `mmcli`, `EMPTY_EUICC`) survived one attended `s2idle` cycle on USB-C power (`echo freeze > /sys/power/state`, `rtc0` `+15 s`, `1/0`, `0` `0x0301` faults; boot ended in a reboot, live pre/post `sha256sum -c` against the off-repo backup was not run during that boot, see [`MODEM-PLAN.md`](MODEM-PLAN.md) Gate M4). Passive `/dev/gnss0` read returned `0` bytes pending userspace MIPC/GNSS session activation (`[U]`). `st21nfc` responded to `nfctool` (`-1` rc `0`, `-p` 2s poll, `-0` rc `0`, I2C IRQ `+532`).

<!-- SPDX-License-Identifier: MIT -->
# Modem plan: MediaTek a900a on 49de024.pcie and google,modem-uart (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 PCIe/DT/NV-guard facts hardware-verified (`9/9` modem NV partitions `ro=1`, modem suspend deferred); mainline bindings and disabled `pcie0`/`modem_uart`/`pci14c3,0900` DTS nodes compiled and schema-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue on Slot B with all 108 UFS disk/partition nodes `ro=1`, root port `0000:00:00.0` (`49de024.pcie`, `1AE0:C001`), platform node `49de024.pcie:pci@0:modem@0` (`pci14c3,0900,pciclass,0d40`), and `modem_uart` (`google,modem-uart`) are present in DT/sysfs with no modem driver bound and `0` modem PCI endpoints enumerated in rescue. Read-only sysfs checks across `/sys/class/block/sd*/uevent` and `/sys/class/block/sd*/ro` verified all `9/9` modem NV partitions remain `ro=1`, and modem suspend remains disabled until `s2idle` and modem wake are verified. Offline on `linux-omamobile` local staging branch `malibu-tier6-soc-complete` (based on `malibu-tier5-peripherals`, both local staging branches not yet published on GitHub), `mediatek,a900a-modem.yaml`, `google,modem-uart.yaml`, and disabled `pcie0`/`modem_uart`/`modem@0` DTS nodes passed `ARCH=arm64 LLVM=1 W=1`, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Preserve modem NV & firmware integrity** (`ro=1` storage guard across all 9 NV/firmware partitions, zero Linux writes to UFS NV partitions, verified off-repo backups before any CP power-on).
2. **Bring up `pcie0` (`49de024.pcie`) host link and `google,modem-uart` sideband** on mainline behind `status = "disabled"` -> gated bring-up overlay, cleanly separated from `49de08c.pcie` (Wi-Fi).
3. **Establish MediaTek `a900a` (`pci14c3,0900`) IPC / AT / MBIM / WWAN data & SMS** without compromising USB NCM or AoC.
4. **Gate `s2idle` suspend with the modem active**: keep suspend with the modem active disabled until both `[s2idle]` and modem wake/link recovery are proven on hardware.

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/BRINGUP-NOTES.md`, `device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier5-peripherals`, `malibu-tier6-soc-complete` — not yet published on GitHub)

**Hard rule:** Linux never writes the modem's NV or firmware partitions (`persist`, `protect_f`, `protect_s`, `nvdata`, `nvram`, `modemdp`, `modem_a`, `modem_b`, `devinfo`, `mfg_data`). Every radio step begins with an off-repo checksum verification and a live `/sys/block/sd*/ro == 1` check.

---

## 1. Facts with evidence

### 1.1 Hardware, PCIe slot, and UART nodes (`D1/`, `B1/`)

| What | Value | Evidence |
| --- | --- | --- |
| Modem SoC / PCI ID | MediaTek `a900a`; DT platform node `/sys/bus/platform/devices/49de024.pcie:pci@0:modem@0`, `compatible = "pci14c3,0900,pciclass,0d40"` | `D1/live DT`, `D1/live sysfs` [V] |
| Modem PCIe root port | `0000:00:00.0`, platform `49de024.pcie` (`compatible = "google,malibu-pcie"`, driver `google-pcie`), PCI ID `1AE0:C001`, port driver `pcieport` | `D1/live sysfs` (`/sys/bus/pci/devices/0000:00:00.0`) [V] |
| Separate Wi-Fi PCIe root port | `0001:00:00.0`, platform `49de08c.pcie` (`google,malibu-pcie`), hosts Wi-Fi `pci14e4,4390` / `14e4:4438` (`bcmdhd4390`) | `D1/live sysfs`, `BRINGUP-NOTES.md` [V] |
| Rescue PCI endpoint state | `49de024.pcie:pci@0:modem@0` has no `driver` symlink; `0` modem PCI endpoints enumerated in rescue | `D1/live sysfs` (`lspci -nn`, `/sys/bus/platform/devices/49de024.pcie:pci@0:modem@0/driver`) [V] |
| Modem UART node | `/sys/bus/platform/devices/modem_uart`, `compatible = "google,modem-uart"`, no `driver` symlink in rescue | `D1/live sysfs` [V] |
| Modem suspend gate | Suspend with the modem active is unverified on `kodiak` and stays disabled; `/sys/power/mem_sleep` reads `s2idle [deep]` | `D1/live sysfs` (`/sys/power/mem_sleep`) [V] |
| Modem-to-AoC voice PCM | Shared audio DSP path required for cellular voice audio; `/proc/asound/cards` is empty (`0` AoC ALSA cards in rescue) | `D1/procfs` (`/proc/asound/cards`) [I — pending AoC + modem IPC bring-up] |

### 1.2 NV, calibration, and firmware partition guard (`D1/`, `B1/`)

| What | Value | Evidence |
| --- | --- | --- |
| Partition layout difference vs `cheetah` | No classic `efs*` or `modem_userdata` nodes exist on `kodiak` (MediaTek NV layout uses `protect_f`, `protect_s`, `nvdata`, `nvram`, `modemdp` alongside `persist`, `modem_a`, `modem_b`) | `B1/BRINGUP-NOTES.md`, `D1/live sysfs` [V] |
| Sysfs `PARTNAME` lookup | Live kernel exposes `sdX<N>` under `/sys/class/block/` (`140` total entries including `loop*`/`ram*`) with `PARTNAME=` in `uevent` (not `/sys/class/block/<PARTNAME>/ro`) | `D1/live sysfs` [V] |
| Live `ro=1` NV verification | Read-only inspection of `/sys/class/block/sd*/uevent` (`PARTNAME=`) and `/sys/class/block/sd*/ro` verified `9/9` NV/radio partitions `ro=1` (zero NV writes), whole-disk `sda..sde/ro == 1`, and `108/108` UFS nodes `ro=1` | `D1/live sysfs` [V] |
| Named UFS partitions (`sda` / `sdd`) | `persist` (`sda1`), `protect_f` (`sda5`), `protect_s` (`sda6`), `nvdata` (`sda7`), `nvram` (`sda8`), `modemdp` (`sda9`), `modem_a` (`sda22`), `modem_b` (`sda32`), plus `devinfo` (`sdd1`), `mfg_data` (`sdd4`) | `D1/live sysfs` (`/sys/class/block/sd*/uevent`), `NOTES.md` [V] |

### 1.3 Stock vs mainline blockers (`D1/`, `L/`)

| Blocker | Current state | Evidence |
| --- | --- | --- |
| `pcie-google-malibu` host driver | Stock D1 binds `google-pcie` (`49de024.pcie`); mainline local staging branches currently carry DT bindings (`google,malibu-pcie.yaml`) and disabled `pcie0`/`pcie1`/`pcie_phy` DTS nodes only | `D1/live sysfs`, `L/malibu-tier5-peripherals`, `L/malibu-tier6-soc-complete` [V] |
| MediaTek `a900a` (`pci14c3,0900`) driver | No mainline `a900a` PCIe modem/IPC driver is wired on `kodiak` yet (upstream `mtk_t7xx` targets older `t7xx` IDs; protocol/boot/RFS differences on `a900a` unverified) | `D1/live sysfs`, `L/malibu-tier6-soc-complete` [I] |
| `google,modem-uart` sideband | Platform node present in Stock DT and disabled in `malibu.dtsi`; driver/power-handshake contract on `malibu` unverified on hardware | `D1/live sysfs`, `L/malibu-tier6-soc-complete` [V/I] |
| NV daemon / RFS userspace path | MediaTek `nvdata`/`nvram`/`protect_f`/`protect_s` persistence policy (RAM-copy vs read-only overlay) unverified; must never mount or write raw UFS NV partitions | `B1/BRINGUP-NOTES.md` [I] |
| Suspend with modem up | `/sys/power/mem_sleep` defaults to `[deep]` in Stock D1 rescue and modem suspend remains gated off; modem wake / link-down during `s2idle` unverified | `D1/live sysfs` (`/sys/power/mem_sleep`) [V] |

---

## 2. Design and options

1. **Strict `pcie0` / `pcie1` isolation (`49de024.pcie` vs `49de08c.pcie`):**
   - Modem (`pcie0`, `49de024.pcie`) and Wi-Fi (`pcie1`, `49de08c.pcie`) sit on separate `google,malibu-pcie` root ports. Keep `pcie0` and `modem_uart` `status = "disabled"` in `malibu.dtsi` and `malibu-kodiak.dts` until Wi-Fi (`pcie1`) and `pcie-google-malibu` link training are independently proven, then bring up `pcie0` behind a single-subsystem bring-up overlay.
2. **NV protection before any CP boot:**
   - Because `kodiak` uses `protect_f`, `protect_s`, `nvdata`, `nvram`, `modemdp`, `persist`, and `modem_a/b` instead of `cheetah`'s `efs*`, every modem guard and backup check must resolve partitions by `PARTNAME=` in `/sys/class/block/sd*/uevent` and verify `9/9` `ro=1` before starting any modem loader or RFS service. Any future NV writes must target a RAM copy or an explicitly allow-listed `userdata` overlay, never UFS NV partitions.
3. **Keep modem suspend disabled until `[s2idle]` + modem wake are verified:**
   - Do not enable `omamobile-sleep` or allow suspend with the modem active until `POWER-PLAN.md` Gate P4 switches `/sys/power/mem_sleep` to `[s2idle]` and modem wake/link recovery is tested cleanly.

---

## 3. What was built (local staging branches on `linux-omamobile`, not yet published on GitHub)

| Local staging branch | Subject | Scope |
| --- | --- | --- |
| `malibu-tier5-peripherals` (not yet published) | `dt-bindings: google: add Malibu Tier 5 bus, pinctrl, CPM GPIO, and PCIe bindings`; `arm64: dts: google: add disabled Malibu Tier 5 peripheral controllers` | `google,malibu-pcie.yaml`, `google,malibu-pcie-phy.yaml`, disabled `pcie_pinctrl`, `pcie_phy`, PCIe SGIAs in `malibu.dtsi` |
| `malibu-tier6-soc-complete` (not yet published) | `dt-bindings: peripherals: reconcile Malibu Tier 5 audio, haptic, NFC, and modem bindings` | `mediatek,a900a-modem.yaml` (`pci14c3,0900`), `google,modem-uart.yaml`, `MAINTAINERS` |
| `malibu-tier6-soc-complete` (not yet published) | `arm64: dts: google: reconcile Tier 5 peripherals and add modem PCIe slot` | Disabled `pcie0` (`49de024`), `modem_uart` in `malibu.dtsi`, and disabled `pci14c3,0900` modem node in `malibu-kodiak.dts` |

Checks (local staging branch `malibu-tier6-soc-complete`, offline): `dt_binding_check` (`0` errors/warnings), `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` (`0` errors/warnings), `checkpatch.pl --strict --no-tree` (`0` code warnings/checks; intentional missing `Signed-off-by:` pending human DCO).

---

## 4. Risks

- **Irreplaceable NV / IMEI loss:** Writing to `persist`, `protect_f`, `protect_s`, `nvdata`, `nvram`, `modemdp`, `modem_a/b`, or `devinfo` can destroy calibration or brick cellular connectivity. Never weaken `ro=1` or mount NV partitions read-write.
- **Unpowered PCIe BAR / ELBI read aborts:** Reading PCIe ELBI or modem BAR registers while the `49de024.pcie` PHY is isolated or the `a900a` link is idle/down triggers synchronous SoC aborts (SError) or watchdog resets. Never `devmem` or mmap PCIe resource BARs from userspace.
- **Suspend hang with modem active:** Attempting `deep` or `s2idle` sleep before `a900a` wake and PCIe link suspend/resume are implemented risks unrecoverable hangs requiring a forced restart.
- **UFS error-handler / shutdown lockups:** Stopping or rebooting with an uncoordinated PCIe modem active can stall shutdown; test behind watchdog + kmsg streaming and never leave unverified services enabled at boot.

---

## 5. Gated runbook

Ask the human before any flash, reboot, or radio bring-up step (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / NV protections.

### Gate M0 — Read-only NV guard, backup checksum, and PCIe/UART baseline (completed read-only on D1)

- **Commands:** Read-only sysfs/PCI/backup inspection (writes nothing): `grep '^PARTNAME=' /sys/class/block/sd*/uevent`, `cat /sys/class/block/sd*/ro /sys/block/sd*/ro`, `cat /sys/power/mem_sleep`, `ls -l /sys/bus/platform/devices/49de024.pcie:pci@0:modem@0/{uevent,driver} /sys/bus/platform/devices/modem_uart/{uevent,driver}`, `lspci -nn`, and `sha256sum -c` on the off-repo backup `SHA256SUMS`.
- **Expect/Pass:** `9/9` NV partitions report `ro=1`, `sda..sde/ro == 1`, zero writes to NV, modem suspend remains disabled (`mem_sleep` reads `s2idle [deep]`), `0000:00:00.0` (`1AE0:C001`) visible with no bound `modem@0` endpoint, off-repo backup `SHA256SUMS` matches.
- **Stop if:** Any UFS disk or NV partition has `ro != 1`, backup checksums mismatch, or an unexpected NV write occurs.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate M1 — Offline DTB/binding validation & `pcie-google-malibu` compile check (bindings/DTS done; driver pending)

- **Commands:** Build local staging branch `malibu-tier6-soc-complete` (not yet published on GitHub, plus future `pcie-google-malibu` host driver commits) with `ARCH=arm64 LLVM=1 W=1`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict`.
- **Expect/Pass:** `0` errors and `0` warnings; `pcie0` and `modem@0` remain `status = "disabled"` in default `malibu-kodiak.dtb`.
- **Stop if:** Any `W=1` compiler warning, DT schema violation, or accidental default-enablement in `malibu-kodiak.dts`.
- **Rollback:** Fix branch commit before any device boot.
- **Risk:** None.

### Gate M2 — Mainline `49de024.pcie` (`pcie0`) link probe without modem power-on

- **Commands:** With off-repo NV backup verified and `ro=1` confirmed, RAM-boot Slot B with an overlay enabling `&pcie0` (modem driver blacklisted); stream `/dev/kmsg` and load `pcie-google-malibu` manually under `--watchdog`.
- **Expect/Pass:** `49de024.pcie` probes cleanly without touching `49de08c.pcie` (Wi-Fi) or causing SError; `ro=1` holds across all 9 NV partitions.
- **Stop if:** Kernel panic, SError, UFS error, or Wi-Fi/USB drop.
- **Rollback:** Reboot without overlay (`pcie0` stays `status = "disabled"`).
- **Risk:** Medium (first mainline `pcie0` PHY/RC power-on on `kodiak`).

### Gate M3 — MediaTek `a900a` (`pci14c3,0900`) enumeration & `google,modem-uart` handshake

- **Commands:** Behind the M2 overlay + `a900a` modem node enabled (module blacklisted at boot), stream `/dev/kmsg` and load the `a900a` / `modem_uart` driver manually; check `lspci -nn` for `14c3:0900`, control/boot devnodes, and NV `ro=1`.
- **Expect/Pass:** `14c3:0900` enumerates under `0000:00:00.0`, IPC control channel answers firmware/boot-state query, zero writes to UFS NV partitions (`9/9 ro=1`).
- **Stop if:** Link fails LTSSM, MSI/ATU faults, kernel oops, or any NV partition loses `ro=1`.
- **Rollback:** Unload/reboot without overlay; verify `SHA256SUMS` against off-repo backup.
- **Risk:** Medium-high (first CP power-on under mainline).

### Gate M4 — Userspace RIL / data / SMS, then AoC voice & `s2idle` modem gating

- **Status (2026-12-15):** one modem-up `s2idle` entered and woke on `2026-12-15` (ran ahead of M4 while attended on USB-C power via a direct `/sys/power/state` write; that boot ended in a reboot), M4 still open (`cellular` SIM/data/SMS and `systemctl suspend` with the modem active remain `[U]`).
- **Commands:** Only after M3 passes reliably across clean reboots and `POWER-PLAN.md` Gate P4 confirms `[s2idle]`: validate SIM/data/SMS with read-only NV/RAM copies, then test timed `s2idle` sleep/wake with modem idle before enabling modem suspend.
- **Expect/Pass:** Data/SMS work without UFS NV writes; `s2idle` enters and wakes cleanly with `a900a` link recovery.
- **Stop if:** Hang during suspend/resume, UFS error-handler pass, or NV checksum drift.
- **Rollback:** Keep modem suspend disabled and modem unit disabled at boot.
- **Risk:** Medium-high.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Read-only NV & sleep checks (`/sys/class/block/sd*/uevent` `PARTNAME=`, `/sys/class/block/sd*/ro`, `/sys/power/mem_sleep` — writes nothing): `9/9` NV partitions verified `ro=1` (`108/108` UFS nodes `ro=1`, zero NV writes), `/sys/power/mem_sleep` reads `s2idle [deep]`, modem suspend remains disabled.
  - PCIe / DT sysfs: `0000:00:00.0` (`49de024.pcie`, `1AE0:C001`, `pcieport`), `49de024.pcie:pci@0:modem@0` (`pci14c3,0900,pciclass,0d40`, unbound, `0` modem PCI endpoints enumerated), `modem_uart` (`google,modem-uart`, unbound).
- **2026-12-05 (Offline schema & DTB validation on local staging branch `malibu-tier6-soc-complete`, not yet published on GitHub):**
  - `dt_binding_check` (`mediatek,a900a-modem.yaml`, `google,modem-uart.yaml`) and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`: `0` errors, `0` warnings; `checkpatch.pl --strict --no-tree`: `0` code warnings/checks (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. Which exact upstream/ported PCIe host controller driver (`pcie-google-malibu`) and MediaTek `a900a` (`pci14c3,0900`) driver path match `kodiak`'s secure ATU / MSI / boot sequence?
2. Which RAM-copy or `userdata`-overlay mechanism satisfies MediaTek `a900a` NV requests across `protect_f`, `protect_s`, `nvdata`, `nvram`, and `modemdp` while keeping all UFS partitions `ro=1`?
3. What GPIO/UART handshake on `google,modem-uart` controls CP wake/sleep during `s2idle`?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written.

- `[V]` **`pcie0` root port Stage-1 probe on M/:** applying a runtime overlay for `49de024.pcie` (`pcie0`) bound `google-malibu-pcie` and enumerated PCIe0 root port `0000:00:00.0` (`1ae0:c001`, `pcieport`, `[bus 01-ff]`) with zero kernel oopses and `wlan0` (`49de08c.pcie`) undisturbed.
- `[U]` MediaTek `a900a` (`pci14c3,0900`) endpoint enumeration (`pci-pwrctrl` / `mtk_t7xx`), `google,modem-uart`, RFS/NV handling, and cellular calls/SMS/data remain unverified on `M/`. Unverified `pcie0` modem/pwrctrl/`t7xx` code is withheld from draft PR `omamobile/linux-omamobile#367`.

### Mainline 7.3 follow-up (2026-12-13)

- `[V]` **Experimental fork-only `pcie0` / MediaTek `a900a` (`14c3:0900`) Stage 1–4 bring-up on `M/` (`davidsilvasmith/linux-omamobile` experimental branches only; withheld from `omamobile/linux-omamobile#367`):**
  - **Stage 1–3 (`pcie0` link + ATR BAR mapping):** enabling `49de024.pcie` (`pcie0`), `hsios` `CLKREQ#`/`PERST#`, direct `malibu-sgia` INTx mapping, and `pci-pwrctrl` bootstrap/MIF/AP-awake sequencing trained `0000:01:00.0` (`14c3:0900`) at Gen4 x1 (`16.0 GT/s`) with `wlan0` (`49de08c.pcie`) intact; programming outbound ATR with `pci_bus_address()` (`0x20400000` -> `0x10000000` BAR2/BAR4) cleared the earlier BAR2 MHCCIF `UnsupReq` AER (`aer=0`).
  - **Stage 4 (BROM -> PL -> LK -> Linux boot + read-only HBLR NVRAM preload):** preloading the `5` HBLR NVRAM images (`IMPT`, `CALI`, `IML4`, `USER`, `BITMAP`; `~60 MB` total) read-only into RAM from `protect_f`/`protect_s`/`nvdata` while keeping `107/107` UFS `ro=1` (`0` storage writes), together with multi-fragment `MDRFS` reassembly and `ENOENT -> -9` (`MDRFS_FS_FILE_NOT_FOUND`) status mapping, booted `a900a` to `dev_sts=0x00031054` (`stage=4`, `fsm=3`, `md_st=3`, `md_rdy=1`, `ap_rdy=1`, `exp_id=0x0`), served `1474` `MDRFS` + `48` `SAPRFS` requests (`0` new exceptions), completed `nvram_dcm_ram_init()` `ram_task_flush`, and enumerated `wwan0`, `/dev/wwan0mbim0`, `/dev/wwan0mipc0`, `/dev/t7xx_mdrfs`, and `/dev/t7xx_saprfs`. All `MDRFS` writes (`CALI_MERGE`, `BITMAP`, `USER_MERGE`) went only into the tmpfs/RAM copies and were dropped at reboot; live pre/post `sha256sum -c` against the off-repo backup was not run during that specific Stage-4 boot (only `107/107` `sd*/ro=1` and `0` UFS write sectors were checked), while the off-repo backup's `SHA256SUMS` (`13/13` files) passes `sha256sum -c` and live pre/post read-only `sha256sum -c` against it is queued before the next active modem step.
- `[U]` `cldma1_q2` `MBIM_OPEN` still times out (`rxp=0` despite `txp=2`/`txc=2`), `MIPC` (`0x20ce`/`0x20cf`) / `AT` handshake, unhandled `MDRFS` op `0x101c`, cellular calls/SMS/data, and modem `s2idle` (`suspend_noirq` `-110`) remain `[U]`.

### Mainline 7.3 follow-up (2026-12-15)

- `[V]` **Attended modem-up `s2idle` check on `M/` (`davidsilvasmith/linux-omamobile` branch `kodiak-t7xx-gnss-cldma4-c406` at commit `fa88caa7c6e5`):** during the GNSS/L3 boot (`mmcli`, `wwan0mipc0`, `AT+CPIN?` -> `EMPTY_EUICC`, `omamobile-esim` chip info; see [`CONNECTIVITY-PLAN.md`](CONNECTIVITY-PLAN.md)), one modem-up `s2idle` was entered ahead of Gate M4, attended and on USB-C power, via a direct write (`echo freeze > /sys/power/state`, `rtc0` `+15 s` `wakealarm`, not `systemctl suspend`), waking cleanly (`1/0`, `0` `0x0301` faults); that boot ended in a reboot (`reboot-to bootloader`). Live pre/post `sha256sum -c` against the off-repo backup was not run during that 2026-12-15 boot (only `107/107` `sd*/ro=1`, `0` UFS `write_ios`, and `0` write sectors were checked; `.ro_seed_pinned` was active and all `MDRFS` writes stayed in tmpfs/RAM and were dropped on reboot).
- `[U]` M4 remains open: live off-repo NV `sha256sum -c` before/after active modem runs, cellular SIM/data/SMS/voice, and `systemctl suspend` with the modem active remain `[U]`.

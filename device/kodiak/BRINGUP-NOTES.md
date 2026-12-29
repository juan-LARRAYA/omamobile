<!-- SPDX-License-Identifier: MIT -->
# Pixel 11 Pro XL (kodiak) bringup notes

Tracking: https://github.com/omamobile/omamobile/pull/231

## Current state
- **2026-11-01 (`CD1A.260905.001.B1` unit):**
  - Bootloader unlocked
  - Stock CD1A.260905.001.B1 on slot B (factory flash-all.sh). On 2026-11-01 OrangeFox’s recovery replaced slot B’s vendor_boot (stock copy saved by the installer at backup/20261101-151204/vendor_boot_b before the rebuild).
  - Stock recovery did not provide adb root, so OrangeFox was installed on slot B to take the read-only calibration backup.
  - Slot A is the safety slot (do not flash)
  - device.conf has partition sizes, AVB values, and confirmed board id/rev
  - Critical calibration partitions backed up off-device with SHA-256 checksums  
    (persist, modem_a/b, nvdata, nvram, devinfo, trusty_userdata).  
  - Calibration backup taken from OrangeFox recovery (read-only `dd` of the by-name nodes, pulled off-device, contents at that time; recovery may have mounted persist/metadata). Not a clean stock baseline.  
  - OrangeFox was installed via the AIO installer (`install-desktop.sh`) after the factory flash and OTA sideload, and before the calibration backup.
  - The installer replaced only the recovery part of `vendor_boot` on slot B. Slot A remains stock.
  - It did not write `vbmeta`, `boot`, or `init_boot`.
  - No plan to restore stock `vendor_boot` on slot A (it was never changed).
  - Images and SHA256SUMS live in a local `kodiak-critical/` directory (not in the repository).  
  - No classic efs*/modem_userdata nodes exist on this device.
- **2026-12-03 / 2026-12-04 (`CP4A.261105.040.D1` B0 unit):**
  - Dual-slot synced to `CP4A.261105.040.D1` (`spacecraft-17.4-16729013` on both slots A and B); Slot A stays untouched stock `CP4A.261105.040.D1`.
  - Fresh read-only calibration/recovery backup (`persist`, `nvdata`, `nvram`, `protect_f`, `protect_s`, `modemdp`, `modem_a`, `modem_b`, `devinfo`, `trusty_persist`, `trusty_userdata`, `metadata`, `mfg_data`) pulled off-device via Slot-B Stock-D1 NV-rescue RAM boot (`ro=1` across all 108 UFS nodes) and SHA-256 verified on-device and across two independent host disks.
  - Slot B booted mainline `7.3.0-rc6-omamobile-push1-ge69bee18cf7c` (M1/G7/G8: USB SSH, read-only UFS scan, tmpfs `/dev/loop0` Omarchy root) via `fastboot flash *_b` + `fastboot set_active b`, then booted the Stock-D1 RAM-overlay session below (`userdata` never flashed).

## Still needed
- [x] Slot-B backup of stock boot images (taken before OrangeFox install; stock vendor_boot_b also saved by the installer at backup/20261101-151204/vendor_boot_b)
- [x] Calibration partition backup (see above, plus fresh 2026-12-03 Stock-D1 read-only rescue backup)
- [x] Mainline `v73` Slot-B RAM-root boot (M1/G7/G8, tmpfs `/dev/loop0` Omarchy root; `userdata` untouched)
- [ ] Persistent Omarchy build / `userdata` install on slot B

## Stock facts (build CD1A.260905.001.B1 baseline)
- SoC: Tensor G6 (malibu), compatible "google,mbu"
- GPU: PowerVR
- RAM: 16 GB Samsung LPDDR5
- Storage: 512 GB Micron UFS 4.1
- Kernel: 6.12.69-android16-6-g5c5f2fea42dd-ab15835541-4k
- Boot image header: v4
- DTB lives in vendor_kernel_boot.img
- DTBO entry 37: id=0x80406 rev=0x10000
- Bootloader: spacecraft-17.4-16238327 (both slots)
- Partition mapping (from recovery sysfs/by-name): all on sda — boot_b (sda23), init_boot_b (sda24), vendor_boot_b (sda25), vendor_kernel_boot_b (sda26), dtbo_b (sda27), userdata (sda42).

## 2026-12-04: Stock CP4A.261105.040.D1 RAM-overlay subsystem & bus findings

- **How the session ran:** Flashed the five Slot-B boot partitions (`boot_b`, `dtbo_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`) with the stock `CP4A.261105.040.D1` 4K kernel (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`), a custom NV-rescue initramfs, and DTBO entry 37 (`usb-psy-name` NOP'd) via `fastboot flash *_b` + `fastboot set_active b`; `userdata` and Slot A were not flashed. The Omarchy 4.5.0 userspace ran in RAM from a tmpfs-backed `overlayfs` over a read-only `/dev/loop0` ext4 image with all 108 UFS disk/partition nodes kernel-locked `ro=1`. Each userspace hardware write step below ran on its own.
- **Display & DRM (`vs_drm`):** Verisilicon `dc9x00` DPU + MIPI DSI2 panel (`1344x2992@120` on `DSI-1`; `dwc_dptx.ko` required for `sswrp_dpu@f400000:display-subsystem` component binding). Backlight is sysfs-controlled (`/sys/class/backlight/panel0-backlight`, tested values 2960–5960). Note for Wayland compositors on the stock D1 kernel: `vs_drm` returns `-ENOSYS` on cross-fd `drmPrimeFDToHandle` for exported dumb buffers (`get_sg_table` missing), requiring either GEM flink (`DRM_IOCTL_GEM_FLINK`/`OPEN`) or SW/SHM buffers until a full Linux DRM driver is wired.
- **Touch (`da2c000.spi` + `synaptics_tcm_touch` + `gti.0`, userspace sysfs write):** `synaptics_tcm` binds on `da2c000.spi` (`spi8.0`) and registers `gti.0` (`event1`: `ABS_MT_POSITION_X=0..13439`, `ABS_MT_POSITION_Y=0..29919`, `max slot 9`). Stock Android boots leave `/sys/devices/virtual/goog_touch_interface/gti.0/{offload_enabled,v4l2_enabled}=1`; direct Linux evdev operation ran on its own by writing `offload_enabled=0`, `v4l2_enabled=0`, `force_active=1`, `sensing_enabled=1`, `irq_enabled=1` (`self_test=PASS`).
- **Wi-Fi 7 (`BCM4390` over Malibu PCIe `pcie@49de08c`, domain 1):** Enumerates `0001:01:00.0` (`[14e4:4438]`, `chipid=0x4390`, `wlan0`) using `lpm_pm_domains`, `pci-pwrctrl-core`, `phy-google-pcie`, `google-pcie-v2`, and `bcmdhd4390` (`*_4390_b1` firmware/nvram/clm).
- **Bluetooth (`BCM4390B1` over `da24000.uart` -> `/dev/ttyS1`, userspace GPIO write):** Stock `nitrous.ko` probes `-EFAULT` if Netlink protocol `31` is already taken. Running on its own via Linux GPIO chardev v2 (`GPIO_V2_GET_LINE_IOCTL` / `GPIO_V2_LINE_SET_VALUES_IOCTL`) on `device-wakeup` (`gpiochip4:41`, initial `0`), `shutdown` (`gpiochip9:19`, initial `0`), `regon-ff` (`gpiochip4:27`, initial `0`), and `bt-ble-dbo-le` (`gpiochip9:20`, initial `1`; `host-wakeup` is `gpiochip4:42`) in sequence: `shutdown=0`, toggle `bt-ble-dbo-le` `0->1->0` (`50 us` steps) then `regon-ff` `0->1->0` (`100 us` after), wait `30 ms`, set `shutdown=1`, repeat the `bt-ble-dbo-le` and `regon-ff` `0->1->0` toggles, then set `device-wakeup=1` (`20 ms` settle; cleared `device-wakeup=0`, `shutdown=0`, and toggled both FF lines again on exit). That brought CTS up cleanly, attached `hci0` (`btattach -B /dev/ttyS1 -P bcm` + `brcm/BCM.hcd`), and registered BlueZ A2DP/HFP/AVRCP profiles (profiles registered; audio/HFP voice not heard/tested).
- **Haptics & Audio amps:** Cirrus Logic `cs40l27b@43` on `i2c@3a1cd000` (`ID: 0x40A270`, rev `0xB2`, 14 RAM waveforms via `cs40l26-i2c`), plus dual TI `tas25xx` (`revid 0x30`) on `da21000.i3c-master` (`15-0048`/`15-0049`).
- **Camera LWIS & Torch (`flash@0` / `i2c@3a1ca000`, separate read and write runs):** `lwis.ko` exposes `lwis-flash-lm3644` (`492:30`, `i2c-addr=0x63`) via `LWIS_CMD_PACKET` (`0xc0104c64`). On its own, `DEVICE_ENABLE` (`0x10100`) + read-only `REG_IO` (`0x30000`, `LWIS_IO_ENTRY_READ=0`) read `0x0c` (`dev_id=0x02`), `0x01` (`enable=0x80`), and `0x0a`/`0x0b` (`flags=0x00/0x00`) before `DEVICE_DISABLE` (`0x10200`). A separate torch test (`LWIS_IO_ENTRY_WRITE=2`, ran on its own) enabled the device, wrote `0x05=0x08`, `0x06=0x08`, and `0x01=0x0b` (torch on), then wrote `0x01=0x00` (off) and disabled it. `lwis-pwrseq-{base,rmain,fmain,ruw,rtele}` and `lwis-sensor-{bastet,taotie-front,taotie-uw,barghest}` enabled cleanly, while sensor read-only `REG_IO` at `0x0` returned `-125` (`-ECANCELED`, `lwis-i3c-proxy-dev: Cannot find I3C instance`; `snps,dw-i3c-master-1.00a` controller binding still needed).
- **Subsystem exclusions during tethered RAM bringup:** `aoc_alsa_dev`, `google-bms`, `tcpci_*`, `max77779-*`, `p9221`, `google-dpa`, `gxp`, `h2omg`, `mtk_pcie`, `vpu`, and `trusty-*` remain unloaded to preserve USB NCM stability and avoid Trusty/AoC/Type-C state changes.

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (`#357`–`#398`, author sign-off pending) or on fork-only display/DTS branches (`kodiak-malibu-display-first-light`, `kodiak-malibu-dts-c97`).

- `[V]` **From RAM overlay to mainline:** the stock-D1 findings above were measured with the vendor kernel. The same blocks were then brought up on mainline `7.3.0-rc6`: `da24000` UART as `hci_uart_bcm` (`#385`, `#386`), `49de08c` PCIe as `google-malibu-pcie` (`#367`) with `brcmfmac` (`#390`), `da2c000.spi` as `dw_spi_mmio` (`#391`) with `synaptics-tcm` (`#358`), `cs40l26` haptics (`#384`), `da9188-rtc` (`#363`), `max77779` fuel gauge/charger (`#357`), `google-malibu-wdt` (`#392`), `dwc3-google-malibu` (`#395`), `pinctrl-google-malibu-lsioe` (`#396`), `clk-google-malibu-cpm` (`#397`), `ufs-malibu` (`#398`), and `google,mba-ctrl` / `google,malibu-aoc` (`#393`, `#394`).
- `[V]` **Order that worked:** `wlan-reg-on` (a `regulator-fixed` on `hsios_ufs_gpio` line 10) is shared by Wi-Fi and Bluetooth, so it is described once and referenced by both `bluetooth` (`vbat-supply`) and `pcie1` (`vpcie3v3-supply`). Risky blocks (PCIe, genpd, pinctrl) were loaded as runtime `.ko` modules only after USB SSH was up.
- `[V]` **Recovery used for every test:** the watchdog (`google-malibu-wdt`), `panic=5 oops=panic`, and the `max77779sp-reboot-mode` (`#364`) bootloader scratchpad register (`rsbm_raw`) were armed before each experiment; `/sys/fs/pstore/console-ramoops-0` was read after every reset.

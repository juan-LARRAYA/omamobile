<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Kernel (linux-omamobile) (part 1 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1399. Two devices on one SPI bus with GPIO chip selects are checked
  against what the controller does with its native chip select.** *Why:* on
  `omamobile` the s3c64xx driver drives the native one as well, so a volume or
  limit written to one of k#460's amplifiers would reach both. *Check:* for a
  board with `cs-gpios`, read the host's `set_cs` on the base for GPIO devices,
  and `git merge-base --is-ancestor` each fix the message names. *From:* kernel
  #460, round 98, 2026-12-24.
- **L-1398. When a driver change turns on a firmware handshake offload, read
  what the supplicant does with that flag for every key type, not only the one
  tested.** *Why:* wpa_supplicant 2.11 and 2.12 stop handling handshake frames
  for all key types once the PSK offload is advertised, but hand over the key
  only for PSK and FT-PSK. *Check:* grep `WPA_DRIVER_FLAGS_4WAY_HANDSHAKE_PSK`
  in `wpa_supplicant.c`, and walk PSK, PSK-SHA256, FT-PSK, SAE and Enterprise
  through the driver's connect function. *From:* kernel #471, round 98 (from
  reading the source; not yet confirmed on a phone), 2026-12-24.
- **L-1397. When two PRs add a guard for the same missing state, compare their
  return values, not only the conflict.** *Why:* #464 leaves a bound device
  without driver data and returns 0 from suspend; #390 returns -EBUSY there,
  which would block every suspend. *Check:* `git grep` the guard's condition in
  both heads and walk the state one creates through the other. *From:* kernel
  #464 with #390, round 98, 2026-12-24.
- **L-1396. When a driver asks the firmware again while handling a queued
  event, treat "the answer is about something newer" and "no answer" as
  different cases.** *Why:* #464 treated both as an unknown target and
  disconnected a working link. *Check:* for each event handler with a second
  firmware query, walk two events in a row before the first is handled, and see
  what the second one finds. *From:* kernel #464, round 98, reported by
  Somnius, 2026-12-24.
- **L-1395. A suspend callback that returns an error when its device isn't
  working is checked for the device that never works again.** *Why:* #390's
  `-EBUSY` guard is right during setup and stops the whole phone from sleeping
  after a failure. *Check:* for each new error return in a suspend path, name
  the state that causes it and what ends that state. *From:* kernel #390, round
  98, 2026-12-24.
- **L-1394. A property write that queues work is checked against the unwind
  order.** *Why:* devm cancelled the poll before the supply went, so a write
  re-armed it. *Check:* for each `mod_delayed_work` or `schedule_*` in
  `set_property`, find the cancel and the unregister and which comes first; ask
  for `disable_delayed_work_sync` or a gate flag. *From:* kernel #479, round
  98, 2026-12-24.
- **L-1393. A new power-supply attribute is checked against every script that
  tests for its presence.** *Why:* `[[ -w charge_control_end_threshold ]]` in
  the 9a's package switched to a branch that never lifts an inhibit. *Check:*
  `git grep -n '<attribute>' origin/main -- packages` in omamobile, then run
  each hit on a stand-in sysfs with and without the file, from the state a
  crash leaves. *From:* kernel #479, round 98, 2026-12-24.
- **L-1392. A node that describes something an older comment calls "not
  described yet" is grepped for that comment.** *Why:* `mfc`'s comment relied
  on `pd_mfc` being absent. *Check:* `git grep -n '<label>' <head> -- <dtsi>`
  for every new label. *From:* kernel #478, round 98 (found by Somnius),
  2026-12-24.
- **L-1391. A new power domain "like gs101's" is compared with that SoC's own
  power-off sequence, not only its offset.** *Why:* k#478's twelve offsets were
  right, but Google's zuma table clears `CMU_*_CONTROLLER_OPTION` before
  `CONFIGURATION`, which gs101's doesn't for g2d and mfc, and the driver has no
  such step. *Check:* in kernel/google-modules/soc/gs, diff `<block>_off[]` in
  `cal-if/<soc>/flexpmu_cal_local_<soc>.h` with gs101's; list each extra write.
  *From:* kernel #478, round 98, 2026-12-24.
- **L-1390. A cleanup added to a retry loop is followed out of the loop's last
  failure as well.** Kernel #474's loop cleans up between attempts and breaks
  before the cleanup on the last one, so the next suspend does it; a guard
  placed in the loop would have left that second path open. *Check:* for each
  error return of the retried call, write down what is still allocated, then
  list every caller of the cleanup function (`git grep -n '<cleanup>('`), the
  next suspend and the driver's remove included, and ask for the check inside
  the cleanup. Extends L-776 and L-727. *From:* kernel #474, round 98,
  2026-12-24.
- **L-1389. The words "confined" and "isolated" next to a restricted DMA pool
  are checked against the reference phone's own comment on its pool.** Kernel
  #473's binding, comment and message said the pool confines a bus-master
  chip's DMA; it only places Linux's buffers, as `gs201-cheetah.dts` says at
  `wifi_dma_pool`, and our own comment on #255 had said the chip "can reach
  only the memory we give it". *Check:* `git grep -n -i
  'confine\|isolat\|protect' <head> -- <the files>` and the commit messages,
  and for each hit name what enforces it (an IOMMU, an S2MPU, or only the
  allocator). Extends L-905 and L-777. *From:* kernel #473, round 98,
  2026-12-24.
- **L-1369. A sysfs or module-parameter knob over `clk_set_rate()` is checked
  for what the writer is told.** The clock core drops the driver's `set_rate`
  error and skips the call when the cached rate matches, so the write reports
  success either way. *Check:* read `clk_change_rate()` and
  `clk_core_set_rate_nolock()` on the base, then ask for a refresh before and a
  read-back after. *From:* kernel #466, round 97, 2026-12-23.
- **L-1357. Panel sequences taken from a phone's dtbo are compared by script
  with the vendor's public panel file, timing by timing.** *Why:* OnePlus's
  file holds four timings whose HBM sequences differ in two bytes and their
  waits; only the 1440x3120 90 Hz one matches, which also proves the right one
  was taken. *Check:* parse each `qcom,mdss-dsi-*-command` array into type,
  wait and payload, diff the payloads against the driver's writes for every
  timing, and name the one that matches. Extends L-412. *From:* kernel #470,
  round 96, 2026-12-23.
- **L-1356. A driver's "turns itself off" promise is walked through a failed
  off, including what the userspace client does next.** *Why:* kernel #470
  keeps `hbm` set after a failed off sequence, then cancels the timer, the
  timed work does not retry, the backlight ignores writes while `hbm` is set,
  and the bridge forgets HBM was on, so one failed DSI write leaves an OLED at
  full brightness. Order checks alone (re-arm, cancel, remove) pass. *Check:*
  for each delayed "off" work, make the off command return an error in both
  callers (the attribute and the work), and list what is still queued, what the
  state flag blocks, and whether the client writes "off" again. Extends L-332
  and L-302. *From:* kernel #470 with #931, round 96, 2026-12-23.
- **L-1355. For a PIO timeout, ask for the FIFO level at the timeout before
  asking for boots.** *Why:* on kernel #204 we asked for A/B boots with one
  amplifier held back, though the other already loaded cleanly on every logged
  boot; the level the driver never reads says in one failure whether the
  transfer or only its interrupt was lost. *Check:* find the early return on
  the wait (`git grep -n -A2 wait_for_completion_timeout <driver>`), and name
  the status register that separates "didn't finish" from "finished, no
  interrupt". Extends L-440 and L-687. *From:* kernel #204, round 96,
  2026-12-23.
- **L-1331. "Ported from" in a commit body is checked against the author and
  sign-off lines.** The sign-off gate passes when one person signs everything,
  so 77 ported commits with the original author dropped came through as ok.
  *Check:* `git log -i -E --grep='(ported|imported|cherry-picked) from'` and
  compare each hit's author and `Signed-off-by` with the source's. *From:*
  kernel #458, round 95, 2026-12-22.
- **L-1330. An opt-in property on one device is checked in the other driver
  that acts on it.** Kernel #465 gates the AK7375's half on
  `omamobile,powered-with-sensor`, but the sensor driver powers any
  `lens-focus` target, so the 7 Pro's ultrawide changed too and the description
  didn't list it. *Check:* for each new opt-in DT property, grep every driver
  the PR touches for the code that serves it, and grep
  `device/cheetah/overlays` for the phandle that reaches it. *From:* kernel
  #465, round 95, 2026-12-22.
- **L-1329. New gates in a clock driver's shared table are writes on every
  phone of that SoC, whatever the device tree uses.** Kernel #460 said its USI1
  clocks "don't change any other board", while `CLK_IS_CRITICAL` and the
  manual-mode list act at registration on the Pixel 9a too. *Check:* for each
  id added to a `samsung_gate_clock` table or a `clk_regs` list, list the
  boards that bind that CMU, and ask whether the read-only list serves the
  bootloader-owned case. Extends L-206 and L-384. *From:* kernel #460, round
  95, 2026-12-22.
- **L-1328. A pin drive value taken from a stock file is decoded through the
  vendor's header.** #459 had 2 (X3) where the vendor's dtsi says X1 (0), while
  the sibling pull request used the same scale correctly. *Check:* fetch
  `include/dt-bindings/pinctrl/<soc>.h` and map each `DRV_Xn`. Extends L-388.
  *From:* kernel #459 with #460, round 95, 2026-12-22.
- **L-1327. A "not set yet" state in a limit-setting driver is checked against
  what a warm reset leaves in the chip, not only against a cold boot.** Kernel
  #450's `temp_range < 0` meant "the bootloader's voltage is in place", while
  its own message said a reset that skips `.shutdown` leaves the driver's 4.48
  V there. *Check:* for each "before the first X, nothing changes" branch, list
  the register values probe can find (bootloader's, this driver's raised one,
  its hold), and walk each with X never arriving. Extends L-1138 and L-1294.
  *From:* kernel #450, round 95, 2026-12-22.
- **L-1326. A poll moved to a freezable workqueue is read for what stays
  programmed while it is frozen.** Kernel #442's fix is right for the bus, but
  it leaves the charger's input limit as it was before the sleep, while the pad
  can restart at a lower profile. *Check:* for each work item a fix makes
  freezable, list the hardware state it keeps current (a limit, a mode), say
  who corrects it during a sleep, and put a read of it at each wake into the
  phone test. Extends L-367. *From:* kernel #442, round 95, 2026-12-22.
- **L-1298. A poll that treats a failed bus read as "the part has gone" is
  checked for what one bad read does, and for the bus's own suspend window.**
  Kernel #442's 2 s poll ran on `system_wq` and stopped itself after one error,
  while `i2c-exynos5` refuses transfers from `suspend_noirq` to `resume_noirq`;
  a phone asleep on a pad could end up not charging, and three clean lift-offs
  awake could not show it. *Check:* for each new `delayed_work` that does I2C
  or SPI, read which workqueue it is on, `git grep -n 'mark_adapter_suspended'
  drivers/i2c/busses/<host>`, and what re-arms the work after an error. Extends
  L-861 and L-332. *From:* kernel #442, round 94, 2026-12-21.
- **L-1297. A fix for lost writes is asked for the run after it and for the
  state of the root that lived through the fault.** *Check:* look in the
  message for a count after the change, and ask for a file system check before
  accepting other results from that install. *From:* kernel #453, round 94,
  2026-12-21.
- **L-1296. A board file made by renaming a sibling's is diffed against it for
  comments that record measurements.** #453 changed "hotdog" to "guacamole" and
  kept "(Android 12 ABL)" and "garbage on this phone" on a phone with another
  bootloader. *Check:* diff the two board files, and for each unchanged comment
  with a date, version, reading or "this phone", ask where it was measured.
  *From:* kernel #453, round 94, 2026-12-21.
- **L-1295. A driver rewritten to a vendor driver's interface is checked for
  the vendor's copyright lines, not only for its SPDX tag.** *Why:* kernel
  #456's header names Google's `qbt_handler` as its source and carries its
  structs, enums and ioctl numbers, but not its two copyright lines; the gate
  checks neither. *Check:* fetch the named vendor file, `head -10` it, and grep
  the new file for each `Copyright` line. *From:* kernel #456, round 94,
  2026-12-21.
- **L-1294. A charger driver that raises the voltage by temperature is read for
  what it does when the reading disappears after the raise, not only before the
  first one.** Kernel #450's `if (!bt.found) return;` is safe at boot, when the
  bootloader's voltage is still set, and unsafe afterwards, when 4.48 V stays
  with nothing checking it; its header described only the first case. *Check:*
  for each early return in a limit-setting path, write down the register's
  value at that point for "never set" and "already raised", and compare both
  with the comment. Extends L-1138 and L-1172. *From:* kernel #450, round 94,
  2026-12-21.
- **L-1264. A pin group's controller is read from the block that encloses it
  in the pinctrl dtsi, not from the nearest `&pinctrl_x {` line above a grep
  hit.** In kernel #318's review, `sed -n` over `zuma-pinctrl.dtsi` printed
  the `&pinctrl_hsi1 {` header next to `bt_ble_dbo`, which read as a group on
  a controller that is disabled on akita; the group is in `&pinctrl_peric1`,
  opened 60 lines earlier, and the decompiled DTB settles it. *Check:* `awk
  '/^&pinctrl_/{c=$1} /<group>: /{print c}' <pinctrl dtsi>` for each group a
  board node uses, then the controller's `status` in the board's decompiled
  DTB. Extends L-306 and L-847. *From:* kernel #318, round 72, 2026-11-29 (a
  near miss).
- **L-1263. A pending driver PR that removes compatibles has them re-grepped
  on main at every round, because a device PR merged in between can add a
  consumer.** #1005 put panther's copy of the old AoC card overlay into
  panther's `DTB_OVERLAYS` minutes after round 70 posted, while kernel #193
  drops those compatibles and its omamobile half (#1091) converts only
  cheetah's file; round 69's grep had found panther's copy in an open PR and
  left it to the merge plan. *Check:* each round, `git grep -n '<each removed
  compatible>' origin/main -- 'device/*/overlays'` and `grep DTB_OVERLAYS
  device/*/device.conf` for every file it finds; a new hit goes into both
  reviews with the converted file. Extends L-1214 and L-730. *From:* kernel
  #193 with #1091 and #1005, round 71, 2026-11-28.
- **L-1214. A driver change that drops old compatibles, beside an overlay that
  moves a board to the new one, is checked against the omamobile overlays that
  use the old ones, applied to the published kernel's DTB to read which driver
  binds, and checked for a version tie between the packages that carry each
  half.** Kernel #193 removed the old compatibles as "nothing published uses
  them", true of the kernel tree only: the 7 Pro's card lives in an omamobile
  overlay in `DTB_OVERLAYS`. #1091's overlay and #193 each apply and build
  with the other's old half, and the card then binds to nothing; on a release
  7 Pro the overlay ships in `omamobile-device-cheetah` and the DTB and driver
  in `linux-omamobile`, with no versioned dependency between them, so a kernel
  package that reaches phones ahead of the device package (the boot-update
  path rebuilds their DTBs) leaves them without call audio. *Check:* `git grep
  -n '<old compatible>' origin/main -- 'device/*/overlays'` and the device's
  `DTB_OVERLAYS`; `fdtoverlay` the whole `DTB_OVERLAYS` onto the published
  board DTB with the new overlay, then `git grep '\.compatible = ' <published>
  <PR head> -- <driver>` for the compatibles each side matches. If neither
  side keeps the other's, the merge plan names the device package version that
  must reach phones no later than the kernel, and "a versioned pair or a
  one-release fallback" goes to the maintainer in both reviews. Extends L-678,
  L-679, L-827 and L-37. *From:* kernel #193 with #1091, round 69, 2026-11-26.
- **L-1213. A gate that fails any W=1 warning in a touched C file turns a
  pre-existing warning into the PR's red check whenever a PR touches that file
  for anything else.** #193 dropped an OF match table at line 953 of
  `aoc_alsa_compr.c`, and two `-Wformat` warnings at lines 671-672 on the base
  failed CI, while CONTRIBUTING §6.2 asks only for no new warnings. *Check:*
  for a red `W=1 builds` line, `git diff <base>...<head> -- <file> | grep
  '^@@'` against the warning's line numbers, and `git show <base>:<file> | sed
  -n '<line>p'` with the types it names; if the line is untouched, say so,
  offer the one-line fix as its own commit, and put the tool's rule (compare
  with the base's warnings, as the device-tree check does) to the maintainer.
  Extends L-30 and L-246. *From:* kernel #193, round 69.
- **L-1212. A "the rail stayed at use count 1 across the sleep" result is read
  through the controller's suspend code before it is called "not powered
  down".** dwc3 in device mode calls `dwc3_core_exit()` on every system sleep,
  so the PHY chain's `phy_exit()`/`phy_init()` ran each time and left the same
  count; the reading alone looked like "nothing calls phy_exit". *Check:* for
  a "use count unchanged across suspend", read the consumer's `suspend_common`
  for the role the board runs in and the PHY driver's exit for its child PHYs,
  and say which calls ran in between. Extends L-116. *From:* kernel #107,
  round 69.
- **L-1211. A driver that writes a new mode for a feature is walked through
  the next probe after a reset that skips its shutdown, for each mode it can
  leave behind.** #124's probe knew the inhibit (mode 4) survives a warm reset
  and handled it, but the new standby mode (0), written while sourcing VBUS,
  only got a warning, and every later write path was gated on flags a fresh
  probe clears, so charging never resumed. The question had been asked as
  "read the boost after a reset", which the hardware answered, and the charger
  side sat in the same code. *Check:* list every value the driver writes to a
  persistent PMIC register, then for each one read probe's handling and every
  later writer's condition (`git grep -n 'set_mode('`), and say what the boot
  after a `sysrq b` does with it. Extends L-213 and L-628. *From:* kernel
  #124, round 69.
- **L-1210. An energy model split away from idle states is asked for its own
  idle measurement, because the EM's inefficient-OPP marking raises a
  cluster's floor and, with no idle state, the cores wait in WFI at that
  floor.** Kernel #300's figures (560 to 464 mA) were taken with #280's C2
  states on; alone, its table keeps the 9a's A520s at 1197 MHz and above, and
  the published 9a tree has no idle states. *Check:* when a PR carries only
  part of a measured set, list which of the measured effects each part can
  cause; for an EM, recompute the inefficient OPPs (L-1139) and ask for the
  idle current from a boot of the part alone, beside the base. Extends L-1139,
  L-482 and C-12. *From:* kernel #300 with #280, round 69, 2026-11-26.
- **L-1209. A driver change that starts reporting the hardware's rate to
  devfreq is read for every governor line that uses `previous_freq`, because
  those lines now see the report, not the request.** Kernel #299's `target()`
  reports a floor-held MIF rate so `trans_stat` counts it, while
  `get_target()`'s hold still compares the new request with
  `devfreq->previous_freq`. *Check:* `grep -n previous_freq <driver>` and
  `drivers/devfreq/devfreq.c` (`devfreq_update_target`,
  `devfreq_monitor_resume`), and for each use say whether it meant "what we
  asked" or "what runs"; then name the floors that can hold the rate above the
  request on each board (`git grep clk_set_min_rate` for the clock, and their
  values against the lowest OPP). Extends L-1068 and L-206. *From:* kernel
  #299, round 69, 2026-11-26.
- **L-1208. When a contributor confirms an assistant co-wrote their commits in
  one repository, their kernel PRs of the same series are checked for
  `Assisted-by:` before the rebase merge.** The johannSo series restored
  `Co-Authored-By` on every omamobile commit after round 66's question, while
  the kernel commits (#282, #283) carry no `Assisted-by:`, and
  `kernel-pr-check` doesn't look for it. *Check:* `git log --format='%h
  %(trailers:key=Assisted-by)' base..head` on each kernel PR of an author who
  answered yes elsewhere. Extends L-216 and L-510. *From:* kernel #282 and
  #283 with #931, round 69.
- **L-1207. A ported driver whose message names another author is checked for
  that author in the commit's `Author:` and sign-offs, not only in the file's
  copyright.** Kernel #304's modemsmem driver kept Richard Acayan's copyright
  and `MODULE_AUTHOR`, while the commit's author and only sign-off were the
  porter's, and the gate said "signed off by their authors". *Check:* `git log
  --format='%an%n%B' base..head | grep -n -i "is .*'s from\|taken from\|ported
  from\|based on"`, and for each hit ask whether the named person is the
  commit author with a sign-off. Extends L-62 and L-594. *From:* kernel #304,
  round 69, 2026-11-26.
- **L-1206. An imported RFC's missing author sign-off is looked for in the
  RFC's own thread before the contributor is asked to get one.** Kernel #302
  carried a driver patch without Joel Selvaraj's `Signed-off-by` and asked how
  to handle it; Joel had posted it in a reply to the RFC two days after it
  went out ("You can include them in future revisions"). *Check:*
  `https://patchwork.kernel.org/api/1.3/patches/<id>/comments/` for the patch
  the gate names, grep the replies for `Signed-off-by:` from the author, and
  hand over the line with a `Link:`. Extends L-594 and L-1146. *From:* kernel
  #302, round 69, 2026-11-26.
- **L-1189. A firmware-written address read through a sliding BAR window is
  range-checked before it is read.** Kernel #295 read a trap record at the
  address the BCM4389 left in its shared area; `brcmf_pcie_tcm_addr()` moves
  the BAR1 window to any address it is given, so an unwritten or corrupt
  pointer reaches an arbitrary backplane address, where a powered-down domain
  faults, on the reference phone's Wi-Fi. *Check:* for each new
  `read_tcm*`/`copy_dev_tomem` whose address came from the device, look for
  `brcmf_pcie_valid_ram_range()` (or the bus's equivalent) before it, and read
  `tcm_addr()` for whether the window follows the address. Extends L-542 and
  L-875. *From:* kernel #295, round 68, 2026-11-25.
- **L-1173. A retry loop whose first step is "nothing to do if the state is
  already good" can skip the cleanup a failed previous attempt left undone.**
  In kernel #294, an attempt that loaded the model but failed to lock is
  followed by one that sees POR clear and returns success without locking.
  *Check:* for each retried function with an early "already done" return, walk
  the case where the previous attempt finished the main work and failed its
  last step, and see whether the early return restores that step. Extends
  L-727 and L-757. *From:* kernel #294, round 67, 2026-11-24.
- **L-1172. A guard-state fix tabulated for the rows its thread names is also
  run for a mid-charge miss followed by a neighbour band's edge.** Kernel
  #290's table (boot, in-band, hot and cold inhibits) was right, and a harness
  row the thread hadn't named showed that a miss while charging lets the next
  reading skip the inter-band hysteresis once, less restrictive than both the
  base and a run with no miss. *Check:* for each band, a row "inside band k
  near its edge, miss, just across into the less restrictive neighbour", run
  on base and head, and say in the review whether the result is the PR's
  stated intent. Extends L-1138 and L-1001. *From:* kernel #290, round 67,
  2026-11-24.
- **L-1146. An out-of-tree patch carried from another downstream tree is
  looked up on patchwork by its subject before its code is reviewed, because a
  newer posting may fix it.** Kernel #285 carried the 2023 v1 of a glink
  wakeup patch; a v2 posted the day before the review fixed a NULL and
  freed-`rpdev` dereference in the rx interrupt and a `CONFIG_PM_SLEEP=n`
  build break, both in the one line the PR adds. *Check:*
  `https://patchwork.kernel.org/api/1.3/patches/?project=<list>&q=<subject
  words>`, list every version with its date and state, diff the newest against
  the PR, and read its changelog for bugs the PR still has. Extends L-580,
  L-581 and L-140. *From:* kernel #285, round 66, 2026-11-23.
- **L-1145. A buffer registered with firmware is kept, not freed, when its
  deregistration fails, and a deregistration the author marks unverified is
  read as one that can fail.** Kernel #283 freed a listener's carve-out pages
  after an unconfirmed deregister call failed, so QSEE could write into the
  next allocation. *Check:* for each register/deregister pair with firmware,
  read the deregister's failure path to the free; the memory stays referenced
  (leaked until reboot, with a log line) unless the firmware confirmed the
  release. Extends L-304 and L-757. *From:* kernel #283, round 66, 2026-11-23.
- **L-1144. A name allow-list in front of a firmware "load this image" call is
  checked for whether the firmware call takes the name at all.** Kernel #283's
  TA allow-list compared the caller's `img_name`, while QSEE's `APP_START`
  takes only lengths and a physical address and names the app from its signed
  image, so any signed TA could load under an allowed name. *Check:* for every
  allow-list a PR puts in front of a firmware or SCM call, write out the
  call's arguments; if the checked field isn't among them, ask for a read-back
  after the call (here `qcom_scm_qseecom_app_get_id()` against the returned
  id) that ties the two together. Extends L-2 and L-458. *From:* kernel #283,
  round 66, 2026-11-23.
- **L-1143. A ramoops size that is not a power of two is rounded down at
  probe, so a layout argument built on it is checked against
  `ramoops_probe()`.** Kernel #282's `pmsg-size = <0x201000>` was meant to
  absorb downstream's extra zone; the kernel runs it as 0x200000 and grows the
  dmesg area instead. *Check:* for each `*-size` in a ramoops node,
  `is_power_of_2`; if not, recompute the zone offsets the way
  `ramoops_probe()` and `ramoops_init_przs()` do and compare with the comment.
  Extends L-245. *From:* kernel #282, round 66, 2026-11-23.
- **L-1142. "Without the property nothing changes" is read against where the
  PR sets the property: a SoC dtsi sets it for every board of that SoC.**
  Kernel #282 gated an RPMh read refusal on a new DT flag and then set the
  flag in `sm8150.dtsi`, so five other SM8150 boards changed on one phone's
  evidence; the binding and driver commits read as inert. *Check:* `git grep
  -n '<property>' <head> -- arch/`, and for each hit in a `.dtsi` list the
  boards that include it (`git grep -l '#include "<dtsi>"'`) and decompile one
  sibling's head DTB for the property. Extends L-849 and L-206. *From:* kernel
  #282, round 66, 2026-11-23.
- **L-1141. A new compatible a board adds to a shared SoC driver's match table
  is checked against the open PRs that change the same driver's data struct,
  which may already give the per-board choice.** Kernel #276 added
  `google,zumapro-komodo-decon` to carry a panel's modes while #181 was
  turning `modes` into per-SoC mode sets chosen by the bootloader's scanout
  size and #202 chose by the panel compatible: three mechanisms for one table,
  and only the new one changes the binding. *Check:* `gh pr list --json
  number,files` filtered to the driver file, `git diff <base> <head> --
  <driver> | grep '^[-+]struct\|^[-+].*_data = {'` per open PR, and name the
  mechanism the board should use. Extends L-104 and L-479. *From:* kernel #276
  with #181 and #202, round 66, 2026-11-23.
- **L-1140. A "the hardware does X whatever we program" claim in a
  shared-driver fix is checked against the vendor driver's register options
  for the same block before the workaround is accepted.** Kernel #291 changed
  s5p-mfc's VP9 NV12 layout because the v15 core "writes rows aligned to 16,
  whatever DPB stride it is given"; Google's
  `mfc_core_set_dec_codec_buffers()` writes a two-bit VP9 stride-alignment
  field in `D_INIT_BUFFER_OPTIONS` (2 when the DT's `vp9_stride_align` feature
  is set, as on gs201 and zuma), and 16 is that field's default. *Check:* grep
  the vendor driver's register setup (`mfc_core_reg_api.c`) for the codec with
  "align" or "stride", then the vendor DT for the feature flag that enables
  the branch; when there is one, ask for it to be tried before the layout
  changes. Extends L-61, L-113 and L-542. *From:* kernel #291, round 66,
  2026-11-23.

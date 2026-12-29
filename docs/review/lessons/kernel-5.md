<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Kernel (linux-omamobile) (part 5 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-584. A kernel option that turns on a feature upstream userspace will
  configure is checked against that userspace's next default, not only
  today's.** #515's zram is inert under the pinned Omarchy 4.0.6, but Omarchy
  4.5.0 ships `zram-size = ram` and `zram-generator` for aarch64, the setting
  the PR's own test hung the 9a with, so merging the driver turns the 4.5 move
  into the switch-on. *Check:* fetch the feature's config at the userspace
  version the image moves to next (here Omarchy's tag), and if the PR's
  evidence says that default is unsafe on phones, put the override in the
  migration plan as a condition of the move. Extends L-433 and L-37. *From:*
  #515, round 45, 2026-11-08.
- **L-626. A per-state "not for s2idle" switch is checked against the s2idle
  fallback, not only `find_deepest_state()`.** When no state above WFI has
  `enter_s2idle`, `do_idle()` calls `cpuidle_find_deepest_state()`, which
  ignores `enter_s2idle`, so kernel #224's state is still entered, through the
  ordinary `->enter` and without `tick_freeze()`. *Check:* read
  `kernel/sched/idle.c`'s s2idle branch down to `call_cpuidle()` for a table of
  WFI plus the marked state, and ask for each state's `time` delta across one
  sleep; an `s2idle_usage` the change makes impossible to increase isn't
  evidence (L-454). *From:* kernel #224, round 46, 2026-11-09.
- **L-627. A platform driver's sleep callback that "refuses before the PCI
  core suspends" its root port runs after it:** children's noirq callbacks
  complete before the parent's (kernel #232). *Check:* for any new refusal in a
  host controller's PM ops, name the devices below it and the phase, and read
  the `dpm_*_suspend_devices()` order (or ask for one `pm_print_times`
  cycle). *From:* kernel #232, round 46, 2026-11-09.
- **L-628. A PMIC register a fix clears at power off is checked for who sets
  it again at boot.** Kernel #233 clears WTSR at power off; our kernel never
  writes it on the S2MPG12, and the value read (0x0f) matches neither stock's
  probe (0x07) nor its restart (0x7f), so the bootloader re-arms it, and if it
  doesn't, a manual reset turns cold and pstore is lost. *Check:* `git grep`
  the register in the driver for every writer, decode the read value against
  the vendor's probe and restart values, and ask for one read after a cold
  boot. Extends L-213 and L-437. *From:* kernel #233, round 46, 2026-11-09.
- **L-629. A stopgap that publishes a sensor's fallback state publishes only
  the values the fallback gets right.** Kernel #234 accepted a MAX77779 with no
  model and, with it, five capacity and time values scaled by the default
  8.5 Ah for a 5 Ah pack. *Check:* for each property a relaxed readiness check
  now publishes, ask whether it depends on what's missing (the model, a
  calibration), and ask for `-ENODATA` for those. Extends L-99 and L-161.
  *From:* kernel #234, round 46, 2026-11-09.
- **L-630. A "logging only" change to a retry path is re-counted against the
  base's current retry count.** Kernel #223 was written against a driver that
  tried the model load once; the release kernel now tries 8 times with 3 inner
  retries per loop, so its two messages can print up to 48 times. *Check:* for
  a new message in a loop, find every loop that reaches it on today's base
  (`git log -L :<function>:<file>` on the callers) and give the worst-case
  count. Extends L-29. *From:* kernel #223 with `28bab7f602ca`, round 46,
  2026-11-09.

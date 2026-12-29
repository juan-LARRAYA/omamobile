<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Shared code and the reference device (part 4 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-566. A doc change we ask for in a shared package's plan is checked for
  which phone it claims.** On #376 we asked that the 7 Pro's MODEM-PLAN stop
  saying "a second start isn't supported" once the code changed; the reworded
  line states the new behaviour as a 7 Pro fact, measured only on the 9a.
  *Check:* for each sentence a PR changes under `device/<x>/`, find the run on
  that device that supports it, or ask for "on the <other phone>; not yet run
  here". Extends L-188 and L-31. *From:* #376, round 45, 2026-11-08.
- **L-567. A public device package tested next to a private companion is
  checked for which safety nets live only in the companion.** #222's oriole
  package installed cleanly, but only alongside a private package carrying the
  reboot watchdog and a boot check, and `device.conf`'s `PACKAGE=` makes the
  public one alone the image's device package. *Check:* when a smoke report's
  package list names a `*-local-*` or private package, ask what it ships, and
  map each safety file to the public package or to a "not supported yet" line
  in the README. Extends L-61, L-158 and L-358. *From:* #222, round 45,
  2026-11-08.
- **L-568. L-8 runs without touching anyone's build directory.** Copy a kernel
  output's `arch/arm64/boot/Image`, the device's DTBs,
  `scripts/dtc/{dtc,fdtoverlay}`, `initramfs.cpio.lz4` and
  `include/config/kernel.release` (and `initramfs.release`) into a scratch
  `KERNEL_OUT`, then run `DEVICE=cheetah images` with main's `bin/omamobile`
  (`git show origin/main:bin/omamobile`) and the PR's from the same worktree.
  `images` writes only `$KERNEL_OUT/images`, and a stale build is fine for a
  before/after compare. *Check:* six equal sha256s. Extends L-8 and L-194.
  *From:* #507, round 45, 2026-11-08.
- **L-569. A fix that updates every `cmp`-pinned copy of a shared source goes
  stale when a new package with the same pin merges first, and then it turns
  main red.** #459 updated seven `reboot-to.c` copies; akita's package, with
  the same `cmp` against cheetah's file, merged two days later (#456), so #459
  as it stands fails akita's `test/all` and needs an akita version that #509
  is about to take. *Check:* each round, for every open PR that edits a file
  other packages pin, `git grep -l '<pinned path>' origin/main --
  'packages/*/test/all'` against the PR's file list, and put the missing
  packages and their next free versions in the merge plan. Extends L-257 and
  L-426. *From:* #459 with #456 and #509, round 45, 2026-11-08.
- **L-570. A test kernel for `bin/omamobile push` needs four steps into its
  `KERNEL_OUT`: `kernel`, `initramfs`, `images` (with `DEVICE=cheetah`) and
  `modules`.** `push` refuses before any write when one is missing ("holds
  images for … an unknown device", "build the initramfs first", the missing
  modules tarball), so a skipped step costs a round trip, not the phone.
  *Check:* a runbook that hands the human a test kernel lists all four with
  the same `KERNEL_DIR`/`KERNEL_OUT`, in that order. *From:* the 2026-11-08 7
  Pro session.
- **L-606. A shared stop-path fix proven on one phone's unit is checked
  against the other phone's unit settings.** #372's rfsd hold makes the 9a's
  modem stop end in `success`, but the 9a's transient unit sends SIGINT to the
  whole control group, while the 7 Pro's `omamobile-modem.service` uses
  `KillMode=mixed` with SIGTERM to `unshare`, which issue #532 found doesn't
  exit. *Check:* for a "now ends in success on both phones" claim, compare
  `KillMode`, `KillSignal`, `TimeoutStopSec` and the main process of each unit
  that runs the shared code, and ask for (or do) a stop on each. Extends L-206,
  L-348 and L-492. *From:* #372 with issue #532, round 46, 2026-11-09.
- **L-607. "Enabled" read from `systemctl is-enabled`, or from "not masked",
  is wrong for a unit started by a vendor wants link in one device package
  and by nothing on the others.** #555's status line did that for a shared
  unit. *Check:* for a switch over a shared unit, list each device package's
  `*.target.wants/` links for it, and read `systemctl show -p WantedBy` rather
  than `is-enabled`. Extends L-137 and L-206. *From:* #555, round 46,
  2026-11-09.
- **L-608. A feature split into "opt-in" and "helper" parts is checked for
  which parts are actually behind the opt-in.** #556's inhibitor waits for
  `modem-suspend-enable`, but sitd's screen-state reporting, written as M6's
  helper, runs on every phone with sitd. *Check:* for each new behaviour in
  the PR, find the condition that gates it in the shipped unit or script, and
  list the devices it reaches with the opt-in off. Extends L-206 and L-458.
  *From:* #556, round 46, 2026-11-09.
- **L-609. A hand copy that one PR's record reveals is checked against the
  package another open PR ships for that phone.** #514's "Current state"
  listed an AoC blacklist in `/etc/modprobe.d` on the 8 Pro, while #453's
  first packaged boot was meant to test the package's own blacklist. *Check:*
  for each hand-installed file a contributor's notes list on a phone, `git
  grep` its role (modprobe, UCM, unit) across that author's open package PRs
  for the device, and add it to that PR's "remove the hand copies" step.
  Extends L-46. *From:* #453 with #514, round 46, 2026-11-09.
- **L-610. A stacked draft that carries another open PR's commits inherits
  that PR's pending reference-phone run, and the review says whose run it
  is.** Kernel #164's per-function diff showed 24 changed functions in
  cheetah's `gs201-csis.o` and 16 in `imx386.o`, all from #63 and #103, whose
  promised 7 Pro capture (10-28) the maintainer still owed. *Check:* map each
  changed cheetah object to the commit and PR it comes from (patch-id against
  the open heads), and grep those threads for the promised run before asking
  the contributor for anything. Extends L-196 and L-480. *From:* kernel #164,
  round 46, 2026-11-09.
- **L-611. A consumer-side "re-apply the pins" fix in a shared driver is shown
  cheetah-neutral through the pinctrl core's early returns, node by node.**
  For kernel #224, gs201's UFS has no `pinctrl-0`, so `dev->pins` is NULL;
  gs101 and zuma have "default" only, so the sleep select is `IS_ERR` and the
  default select hits `p->state == state`. *Check:* the reference phone's node
  and overlays for `pinctrl-*`, then `pinctrl_bind_pins()` and
  `pinctrl_select_bound_state()` on the base. Extends L-228. *From:* kernel
  #224, round 46, 2026-11-09.
- **L-612. Before planning a contributor's own test of a shared-driver path,
  check that their board's DT takes it.** Kernel #223's code runs only with
  `maxim,fg-model`, which on our tree only cheetah and panther have, so the
  author's Pixel 6 can't exercise it with the public tree. *Check:* `git grep
  '<property that gates the path>' github/omamobile -- arch/`, and name the
  phones that can test it. Extends L-490. *From:* kernel #223, round 46,
  2026-11-09.

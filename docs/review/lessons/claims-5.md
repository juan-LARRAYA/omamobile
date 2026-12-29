<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Claims and evidence (part 5 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-653. Release notes started from the previous release's are grepped for
  that release's version and for every sentence that rested on its
  evidence.** #549's Installing section kept `omamobile-cheetah-2026.11.03.tar`
  and its URL, and the Updates line kept "the release was tested with a
  kernel update" from a run of the previous kernel; `tools/release tag` checks
  only the kernel tag and `uname -r`. *Check:* `grep -n '<previous version>'
  docs/release-notes/<new>.md`, `diff` the new notes against the previous
  ones, and for each unchanged claim find the dated NOTES entry for this
  release (or reword it to the date it was shown); the tag stage could refuse
  any other `YYYY.MM.DD` outside a "previous release" line. Extends L-433 and
  L-435. *From:* #549, round 46, 2026-11-09.
- **L-654. A "fixed" line in release notes is checked against the open issue
  and the notes' own known issues.** #549 said a flat battery "recovers by
  itself on most boots" while #169 was open, NOTES said the retry "waits for
  the next real flat battery", and the same notes' known issue told people to
  recover in fastboot. *Check:* for each "new" item that cites an issue, `gh
  issue view N --json state`, and grep NOTES for "not yet", "waits for" and
  "untested" next to the fix. Extends L-29 and L-435. *From:* #549, round 46,
  2026-11-09.
- **L-655. "A kernel update through the hook" is checked against which images
  the hook wrote.** On cheetah the kernel is in `boot` and the DTB and
  initramfs in `vendor_kernel_boot`; #560's record shows `boot_b` "already
  there" and only `vendor_kernel_boot_b` written, with one `linux-omamobile`
  in the release repository, so the "kernel update" was a rewrite of the same
  kernel. *Check:* for a hook or `push` claim, read the per-image "written" and
  "already there" lines and the package versions before and after; a changed
  kernel writes `boot_b`. Extends L-435. *From:* #549 with #560, round 46,
  2026-11-09.
- **L-656. A record of a hook or `push` write that names only some images is
  a reproducibility question.** With the same packages,
  `omamobile-boot-update`'s hook should find all five images "already there"
  on a fresh bundle install (RELEASES §11.4); #560's hook rewrote
  `vendor_kernel_boot_b` alone. *Check:* when a record shows a partial write
  on a fresh release install, ask for the package transaction and for which
  part of the image differs, and compare the hook's saved previous set with
  the bundle's image. Extends L-425. *From:* #560, round 46, 2026-11-09.
- **L-657. A NOTES entry that records harm from a step also updates the older
  gotcha that prescribes that step.** NOTES 11-03 says root over SSH "needs
  `OMARCHY_PATH=…`", the step that let 59 migrations run as root on 11-09
  (#560). *Check:* `grep -n` the older entries for the command the new entry
  warns about. See L-623. *From:* #560, round 46, 2026-11-09.

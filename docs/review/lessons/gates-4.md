<!-- SPDX-License-Identifier: MIT -->
# Review lessons: The gates themselves (part 4 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-549. Every PR that adds a suite to `tests/all`'s one-line loop conflicts
  with every other such PR.** #491 and #492 each appended to the same line and
  comment, and both were green alone. *Check:* `git merge-tree` each open pair
  that touches `tests/all`, and give the resolved line in both reviews.
  Extends L-104 and L-375. *From:* #491 and #492, round 44, 2026-11-08.
- **L-585. `kernel-pr-check`'s sign-off check accepts a `Signed-off-by:`
  anywhere in the message.** Kernel #218, and kernel #220's imported commits,
  had the sign-off outside the trailer block, and the gate said "signed off".
  *Check:* `git interpret-trailers --parse` per commit; the tool could take
  sign-offs from `--parse` output only. Extends L-119. *From:* kernel #218 and
  #220, round 45, 2026-11-08.
- **L-586. A package test file that nothing calls is not a test, and a new
  test file is checked by name against its runner.** #471 added
  `test/mobile-pam-preserve.py`, and neither `test/all`, `test/patches.py` nor
  `test/port45.py` calls it, so CI and every local run were green without it
  ever running. *Check:* for every new file under `packages/<p>/test/`, `git
  grep -n '<basename>' <head> -- packages/<p>` finds a caller other than the
  file itself; then run it once by hand against the input it was written for.
  Extends L-454. *From:* #471, round 45, 2026-11-08.
- **L-587. A fail-closed test of a new "lock everything" mode starts from a
  state where the lock matters.** #503's NFS case packed no allowlist, so the
  guard was read-only with or without the new code. *Check:* for every new
  mode that overrides an allowlist, have the test start with the allowlist
  present, mutate the mode to log and fall through, and the test must fail.
  Extends L-419. *From:* #503, round 45, 2026-11-08.
- **L-588. A new package dependency brings its upstream example config into
  the root image, and the release identifier scan reads it.** dnsmasq, added
  for the Hotspot tile (#525), installs an `/etc/dnsmasq.conf` whose examples
  tripped the scan (#550). *Check:* when a PR adds a dependency to a package
  the image installs, list the dependency's `/etc` files (`bsdtar -tf` on its
  package) and run `tools/release scan` on them before the next release.
  *From:* #525, #550, 2026-11-08.
- **L-589. A PKGBUILD test that runs a tool needs that tool in
  `checkdepends`.** CI's runner and the build image had node and a phone
  didn't, so `check()` failed only in `tools/phone-install-package` (#545).
  *Check:* for every interpreter or command a `check()` or `test/all` runs,
  find it in `depends`, `makedepends` or `checkdepends`, not on the CI host.
  *From:* #545, 2026-11-08.
- **L-631. A detached-signature tamper test changes a byte inside the signed
  data or the signature packet.** gpg ignores bytes appended after a
  signature, so an "append junk, expect BAD" case passes a check that verifies
  nothing new (#547). *Check:* for each negative signature test, flip a byte
  in the middle of the signed file (`printf '\xff' | dd conv=notrunc bs=1
  seek=<n>`) and, separately, one inside the `.sig`, and see both refused.
  Extends L-454. *From:* #547, round 46, 2026-11-09.
- **L-632. A signature check behind an unsigned index proves who signed the
  file, not that it is current.** #547's keyring fetch verifies the package
  against a pinned key, but takes the version from the unsigned `omarchy.db`
  and refetches on any difference, so an older signed keyring would pass, and
  a cache hit uses the extracted files without a re-check (unlike
  `alarm_fetch`, which re-verifies the tarball every run). *Check:* for every
  signed download, name where the version comes from (index or verified
  metadata), whether an older version is refused, and whether the cached copy
  is verified again on use; `curl -I <db>.sig` tells whether the index is
  signed at all. Extends L-371 and L-422. *From:* #547, round 46, 2026-11-09.
- **L-633. An identifier-scan exemption justified by IEEE address bits is
  checked against Bluetooth addressing, and scoped to the file that needed
  it.** #550 skipped group-bit MACs image-wide because "no network card has
  one", but a Bluetooth LE static random address has its two top bits set and
  arbitrary low bits, so the group and locally administered exemptions
  together skip three quarters of them, and a byte-reversed BD_ADDR dump
  likewise. *Check:* for each exemption, feed one of each identifier kind
  AGENTS §1 names (Wi-Fi, Bluetooth public and random, gadget pairs) through
  the rule; prefer a path-scoped or literal exemption to a bit rule, and use
  RFC 7042's `00:00:5e:00:53:xx` for test values. Extends L-145 and L-563.
  *From:* #550, round 46, 2026-11-09.
- **L-634. The release scan's MAC pattern has blind spots a reviewer of an
  exemption should know:** an address after a colon (`tag:`, `id:`, `mac:`)
  never matches the lookbehind, and hyphenated or bare 12-hex forms aren't
  matched at all. *Check:* feed the scan `tag:<mac>`, a hyphenated MAC and 12
  bare hex digits before calling a MAC gate complete. *From:* #550, round 46,
  2026-11-09.
- **L-635. A gate's input collection is checked to land, not only its
  matcher.** The identifiers stage's two `rdump`s into one folder collide on
  the name `omamobile`, debugfs refuses the second, and `>/dev/null 2>&1 ||
  true` hides it, so `/var/lib/omamobile` had never been scanned; two rounds
  of review read the exemptions and took the dump on trust. *Check:* for a gate
  that gathers files (rdump, cpio, tar, find), run the gathering on a fixture
  with one marker file per source and list what arrived, and grep for `2>&1 ||
  true` around it. Extends L-145 and L-421. *From:* #550, round 46 (second
  look, correcting the first-round review), 2026-11-09.
- **L-636. A path-scoped exemption is mutation-tested for its scope, not only
  its content.** #550's tests caught a widened group bit, but not the option
  rule applied in any file, or the path without its leading slash. *Check:* for
  each exemption with a path condition, delete the condition and re-run the
  tests; if nothing fails, ask for an "elsewhere it is found" case. Extends
  L-145 and L-466. *From:* #550, round 46, 2026-11-09.
- **L-637. A count assertion over a series directory is a merge hazard.**
  #471's `test/source-family.py` asserts `== 28`, which fails on the first
  legacy fix, whichever PR brings it. *Check:* grep a PR's new tests for
  literal counts of files that other PRs add to, and ask for a count derived
  from a pinned list. Extends L-454. *From:* #471, round 46, 2026-11-09.
- **L-638. `kernel-pr-check`'s base device-tree build races with itself.** It
  passes every board as an explicit `.dtb` target to one `make -j`, and the
  top-level `%.dtb` rule starts one sub-make per target in the same
  directory, so they race on the directory's `.cmd` files; a "base's device
  trees don't all build" note that names a `.cmd` file and "missing separator"
  is that race, not the base (kernel #220, base `1a9d1d4e9289`,
  `sc8280xp-microsoft-arcata.dtb.cmd:43`). *Check:* the named `.cmd` file is
  complete afterwards, and the same base set builds with `-j1` or as one `make
  $(build)=arch/arm64/boot/dts/<dir>` call; the tool could build the base and
  head lists through a single sub-make. Extends L-30 and L-102. *From:* kernel
  #220, round 46, 2026-11-09.
- **L-639. A new `depends` on a virtual name is checked for its `provides`.**
  #533 added `'omamobile-notification-snapshot>=1'`, and the only provider was
  a commit on the contributor's fork, stacked on an unmerged PR, at a package
  version main had already shipped; CI is green because nothing installs the
  package. *Check:* for every added `depends` or `makedepends` entry that isn't
  an Arch or Omarchy package name, `git grep -n "provides=.*<name>"
  origin/main` and each open PR head; if it isn't on main, put the providing
  PR first in the merge order and check its version against main. Extends
  L-12 and L-426. *From:* #533, round 46, 2026-11-09.
- **L-640. A package bump is checked for version strings the package's own
  code prints.** #536 bumped omamobile-remote to 0.1.2 and the guide's install
  line, but the script's `version` command still printed 0.1.1 (#513 had
  bumped both). *Check:* on every version bump, `git grep -n -F '<old
  version>' <head> -- packages/<p> docs/`, and ask for a test that ties any
  printed version to the `version` file. Extends L-12 and L-263. *From:* #536,
  round 46, 2026-11-09.

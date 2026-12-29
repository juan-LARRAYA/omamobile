<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Shell and scripts (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1388. A unit that is meant to stand down for another through
  `Condition*=` must not be the one that carries the `Conflicts=`.** *Why:*
  systemd resolves the conflict when it builds the boot transaction and keeps
  the unit that has the line; the condition is read later, so both can end up
  not running, with no log line. *Check:* for each `Conflicts=` in
  `packages/*/systemd` and `vendor/systemd`, name which unit should win with
  both enabled, and confirm that one has the line. *From:* #1571, round 98,
  2026-12-24.
- **L-1387. A "don't repeat it" memory in a recovery loop is tested with the
  fault happening again before the next look.** *Why:* in #1574 the script
  couldn't tell "the chip undid my write" from "the cable moved and the switch
  opened again", because both read as the same value, and it then stopped
  recovering the phone's only link. *Check:* against a fake device, inject the
  original fault again between the write and the next poll, and compare the end
  state of the old and the new script; ask for a slow retry instead of none.
  *From:* #1574, round 98, 2026-12-24.
- **L-1368. A script that runs `find` on `/proc/device-tree` starts it with a
  trailing slash, and its test reaches the fake tree through a symlink.**
  *Why:* `/proc/device-tree` is a symlink and `find` doesn't follow one given
  as its start, so #1537's haptics start found no node while its test passed on
  a real directory. *Check:* `git grep -nE 'find "?(\$\{?dt|/proc/device-tree)'
  -- packages tools` for a start without a slash; run the script once with the
  root as a symlink. *From:* #1537, round 97, 2026-12-23.
- **L-1367. A "tap again to go on" guard counts from when the question was
  seen, not from when it was sent.** #1555 stamps the time after
  `omarchy-notification-send` returns, which is at once, while Omarchy can hold
  the card for up to 30 s; the second tap of someone who saw nothing goes
  through the guard. *Check:* for a guard that a repeated action overrides,
  find what tells the script the question was drawn, list each caller that
  ignores its exit status (`git grep -n 'execDetached'`), and ask for the
  question in the caller's own page. Extends L-526 and L-161. *From:* #1555,
  round 97, 2026-12-23.
- **L-1325. A copied unit's `After=` and `Requires=` names are checked against
  the units that exist.** *Why:* systemd ignores an `After=` on a unit that
  isn't there, so the order is lost without a message. *Check:* `git grep -l
  '<unit>' origin/main -- packages/*/systemd packages/*/vendor` for each name.
  *From:* #1537, round 95, 2026-12-22.
- **L-1324. A modprobe `options` line that prevents a hang is checked against
  the kernel branches.** *Why:* an unknown parameter is only a warning, and the
  open kernel fix (#425) has no such parameter. *Check:* grep the published
  kernel and the open kernel pull requests for the name. *From:* #1537, round
  95, 2026-12-22.
- **L-1323. A negated `ConditionPathExists=!<file>` guard is checked for who
  creates the file.** *Why:* with no creator the condition is always true and
  the guard never holds. *Check:* find the path in the package's file list.
  *From:* #1537, round 95, 2026-12-22.
- **L-1322. An optional translate argument is followed into the model's own
  internal calls.** *Why:* with an English default, a forgotten argument is
  silent; `pairingStep()` called `errorMessage()` without it, and the catalog
  check and every test passed. *Check:* for each function that gained `tr`,
  `grep -n '<name>('` in the model as well as the QML, then run each path with
  a catalog that marks every string. Extends L-1259. *From:* #1543, round 95,
  2026-12-22.
- **L-1321. A move from string concatenation to `replace("%1", value)` is run
  with `$$`, `$&` and `` $` `` in the value.** *Why:* JavaScript gives them a
  meaning in the replacement string, so #1543 changed device and song names on
  English phones while every literal compared equal. *Check:* call each changed
  function on base and head with those names and compare the output. *From:*
  #1543, round 95, 2026-12-22.
- **L-1293. A file a unit places in `/etc` outlives the package version that
  guarded it.** *Why:* #997's hook ran only on removal, so replacing the
  hand-installed build with the repository's older package left the drop-in
  without its check. *Check:* for each file a package writes at run time, list
  who removes it on upgrade, downgrade and replacement, and ask for a hook on
  `Upgrade` as well as `Remove`. *From:* #997, round 94, 2026-12-21.
- **L-1292. When a PR adds both a quiet probe and a cache of the probe's
  answer, ask what the cache still saves once the probe is there.** #1527's
  warning went away with `command -v`; the `commandMissing` flag saved one `sh`
  per opening and kept a freshly installed package invisible until the shell
  restarted. *Check:* remove the cache in thought (or in scratch), see whether
  the reported symptom comes back, and if not, find what clears the cache when
  the program is installed. Extends L-738. *From:* #1527, round 94, 2026-12-21.
- **L-1262. A phone tool that makes its own device node is checked for the
  mount it makes it on, because `/run` is `nodev` in our initramfs and on the
  root.** Main's `tools/mark-slot-b` puts its block node in
  `/run/omamobile-mark-slot-b`; `initramfs/init` mounts `/run` `nosuid,nodev`
  and systemd does the same, so the node can't be opened on any phone, and the
  tool's fake-SSH test can't show it. A second Pixel 3a owner found it on a
  first real run. *Check:* `git grep -n 'mknod' <head> -- tools bin packages`
  and, for each, the directory it uses against `grep -n 'nodev'
  initramfs/init` and `findmnt -no OPTIONS <dir>` on a systemd host; ask for a
  test that runs the node step on a `nodev` tmpfs (`unshare -rm`, then `mount
  -t tmpfs -o nodev`) and expects a refusal or the other path. Extends L-697
  and L-454. *From:* #1070, round 73, 2026-11-29.
- **L-1261. A message built from `${v:+...}${v:-...}` is read for the `:-`
  half, which expands to the value itself when it is set.** #1069's "DNS to
  <server>" line came out with the server twice, and its test matched the line
  as a substring, so it passed. *Check:* `git diff <base> <head> | grep -n
  '\${[a-z_]*:-[^}]*}'` next to a `:+` of the same name, run the line with the
  variable set and empty, and ask the test to match the whole line. Extends
  L-454. *From:* #1069, round 73, 2026-11-29.
- **L-1260. A contributor's "I'll turn my local override off for that boot" is
  read for every line of the package file the override shadows, and a tool's
  check of modprobe policy reads `modprobe -c`, not the files.** #282's author
  unblocked `max77759_charger` through a same-named file in `/etc/modprobe.d`,
  which replaces every line of husky's `omamobile-max77759.conf`, and that file
  also blacklists `tcpci_maxim`, which the host-mode tool checks separately.
  The tool's own "is the charger blocked" check greps both modprobe
  directories, so the package's shadowed `/usr/lib` file still satisfies it.
  *Check:* `git show
  origin/main:packages/omamobile-device-<x>/vendor/modprobe.d/<file>` for every
  line, and ask for `modprobe -c | grep` of each module and `lsmod` from the
  boot the go covers; ask for the tool's check to read `modprobe -c`. Extends
  L-609, L-810 and L-867. *Corrected 2026-12-23 (round 96):* `modprobe -c` also
  reads `/run/modprobe.d` and the kernel command line, so a check that guards
  the next boot gives modprobe only the persistent folders with `-C` (L-1343,
  L-1344). *From:* #282, round 72, 2026-11-29.
- **L-1259. A function that starts returning a new kind of string is grepped
  for every caller, render tests behind a switch included.** #1158 made
  `cellularIcon()` return `cell-bars:N` for a drawn stand-in, and five UI
  places were updated, but `test/bar-render.qml` (run only with
  `OMAMOBILE_BAR_RENDER`) still put it into a text glyph. *Check:* `git grep
  -n '<function name>(' <head> -- packages` for every caller, and for each one
  that feeds `text:`, say whether it draws the new form. Extends L-955 and
  L-462. *From:* #1158, round 72, 2026-11-29.
- **L-1258. A `cacheBuffer` raised so that every delegate exists up front is
  priced in the delegate's heaviest resource times the most windows a phone
  keeps open.** #1152's `pitch * 12` makes about 25 cards at open, each with a
  full-window capture buffer, where the default made a handful; the
  description measured up to five windows. *Check:* for a `cacheBuffer` or
  `reuseItems` change, name what each delegate holds (a capture, an image, a
  process), estimate it at the reference phone's resolution, and put a memory
  read with many windows open into the phone test. Extends L-1109 and C-65.
  *From:* #1152, round 72, 2026-11-29.
- **L-1257. A tool that starts sourcing a helper is run from a bundle-shaped
  folder, and every open PR whose test copies that tool alone is run on a
  scratch merge once it lands.** #1137's `tools/lib/out-dir.sh` is the
  bundle's first file two levels deep: `bundle-manifest`, `install-phone`, the
  external installer's `is_path`, `release-upload`'s rsync and
  `tools/release`'s extra-files reader each had to accept it, and only the
  last needed a change. Once it was on main (`672314f8`), #1070's new bundle
  case, which copies `tools/extract-vendor-firmware` alone into a scratch
  folder, failed two checks on the merge while GitHub still showed
  "mergeable". *Check:* `git show <head>:tools/<f>` for each of
  `make-bundle`'s `provision_tools` into `<scratch>/bundle/tools/`, run each
  tool's refusal four ways (by path, through `bash`, through a symlink, from
  another directory) under `env -i`, and grep each reader's path rule, the
  installer's `core/src/manifest.rs` included; after such a commit lands, `git
  grep -n 'cp .*<tool>' <head> -- tests packages/*/test` in the open heads
  that touch the tool, and run their suites on a scratch merge. Extends L-497,
  L-421, L-195 and L-968. *From:* #1137, round 71, 2026-11-28, and #1070 with
  `672314f8`, round 72, 2026-11-29.
- **L-1256. Two open PRs that each change one condition of the same gesture
  are run together on the phone, even when `merge-tree` is clean.** #1150
  shortens the pill's hold to 200 ms, and #887 removes the 120 px route and
  adds a slop; neither conflicts, and together they make the hold the only way
  into recent apps, at a shorter wait, which neither PR's test or run covers.
  *Check:* for a PR that edits a gesture's timer or threshold, `gh pr list
  --search '<the handler or timer id>'` and grep the open heads' diffs of the
  same file for `interval`, `threshold`, `slop` and the handler's other
  branches; when two touch the same gesture, put the combined run into both
  phone tests. Extends L-925 and L-104. *From:* #1150 with #887, round 71,
  2026-11-28.
- **L-1240. A QML "in view" check names the item it measures against.**
  `intro->mapToScene(QPointF(0, 0)).y() >= 0` in #1030's test only says the
  intro starts inside the window; the page sits under a title row, so a cut of
  that row's height (about 34 px) inside the page would still pass. *Check:*
  for any visibility assertion in a Qt test, name the item it is measured
  against (window, page or flickable) and compare with the coordinates of the
  clip that would cut it (`mapToItem(<that item>, ...)`). Extends L-454.
  *From:* #1030, round 70, 2026-11-28.
- **L-1238. A wrapper that adds a stop signal to helpers is read for what each
  helper does on that signal, because a cleanup that never ran before now
  runs.** #998's parent-death TERM reaches `omamobile-bt-agent`, whose
  `finally` turns Pairable off; before, a crashed shell left the agent running
  with the pairing window open. *Check:* for each command a wrapper PR wraps,
  `grep -n 'signal\|SIGTERM\|finally\|atexit' <helper>` and write down what
  its exit path changes (a radio, a lock, a file), then list which of those
  used to be skipped on a crash; put the most consequential one in the phone
  run. Extends L-734 and L-1169. *From:* #998 with #1089, round 69.
- **L-1184. A change that makes a daemon offer a mode it didn't offer before
  is read against what upstream's own scripts pick when that mode appears.**
  #1045's stand-in driver adds `performance`, and Omarchy's
  `omarchy-powerprofiles-set` picks it on AC by default at every session
  start; the PR's description and test covered only the owner's explicit
  choice. *Check:* `bsdtar -xOf` the pinned package's callers of the daemon
  (`grep -a -l '<daemon CLI>'` over its files), find each default and fallback
  branch that names the new value, and walk a fresh session on each power
  source with no saved state. Extends L-1166 and L-818. *From:* #1045, round
  68, 2026-11-25.
- **L-1171. A test that reads the real machine (a fixed system path, the real
  `systemctl`) passes on a laptop and fails on a provisioned phone, where
  `tools/phone-install-package` runs `check()`, and a test that leans on the
  host's speed fails on the slower build host.** #933's "not installed" case
  read `/usr/lib/omamobile-vendor/gnss/root`, which a provisioned phone has;
  the set-pin keeper test forked once per `/proc` entry and raced on the build
  host (#1017). *Check:* `grep -n '"/usr/\|"/etc/\|"/var/\|/proc\|systemctl'
  <test>` for every path or command the test doesn't point at a stand-in, and
  say what a provisioned phone holds there; for a test that waits on a scan or
  a loop of forks, ask for a bound that doesn't depend on the host's speed.
  Extends L-933, L-1132 and L-454. *From:* #933 and #1017, the maintainer's
  assistant, 2026-11-24.
- **L-1170. A test that binds a Unix socket under its temporary folder fails
  where that path passes about 108 bytes (`AF_UNIX path too long`), and a
  phone's build folder does.** `tools/phone-install-package
  packages/omamobile-shell` could not install any shell on the Pixel 7 Pro
  until #1037 bound the install-hook test's socket by its short name from
  inside the folder; the tests of install-link, mmd, modem-sit and libfprint
  still bind full paths. *Check:* for a test that makes a socket (`AF_UNIX`,
  `UNIX-LISTEN`, `nc -lU`, `QLocalServer`), ask for a short name bound from
  inside the folder, or run it once with `TMPDIR` set to a folder whose path
  is 100 bytes long. Extends L-589 and L-334. *From:* #1037, the maintainer's
  assistant, 2026-11-24.
- **L-1169. A fix that relies on the parent-death signal is checked against
  how the parent's supervisor restarts it: an in-place restart under the same
  PID sends no signal.** #998's `setpriv --pdeathsig` covered the shell's end
  and an ordinary restart, and the author's palmtop run found that
  Quickshell's crash handler restarts the shell under its own PID, so the old
  helpers stayed and a second set started. *Check:* for a `pdeathsig`,
  `PR_SET_PDEATHSIG` or `prctl` change, find out whether the parent can
  restart without exiting (an `exec` of itself, a crash handler), and ask for
  a run of that path with the children counted. Extends L-734 and L-468.
  *From:* #998, round 67, 2026-11-24.
- **L-1168. An idempotency guard added on a review's suggestion is walked
  through the failure of the step between the saved state and the new one.**
  #995's `was_off = self.cfun == 0` made a repeated `radio on` harmless, and
  also made a `radio on` after a failed `AT+CFUN=0` (IMS already withdrawn,
  level unchanged) skip the restore that the earlier head would have run.
  *Check:* for a guard keyed on a state variable, list each step between
  reading the variable and updating it, make each raise in turn in the
  simulator, and ask what the next call does; a side effect done before the
  failing step needs its own flag. Extends L-1133 and L-757. *From:* #995,
  round 67, 2026-11-24.
- **L-1167. An Omarchy patch that changes layout by width is computed with the
  rounding of both sides and the phone's margin before a reference-phone run
  is asked for.** #1026's condition compares two rounded values
  (`fittedContentWidth` and `Style.space`), so it is false at full width by
  construction; with `availableCardWidth = screenW - 2 * Style.gapsOut`, the 7
  Pro's 480 px keeps the old branch. *Check:* read the helper that produces
  each side of the comparison in the pinned package (`bsdtar -xOf` the signed
  package), write the reference phone's value of each, and say which branch it
  takes; ask for a run only if it takes the new one. Extends L-703 and L-491.
  *From:* #1026, round 67, 2026-11-24.
- **L-1166. A shell PR that loads an upstream component unchanged is reviewed
  for everything that component offers, not only what the PR's description
  shows.** #1024 loads Omarchy's power, network and Bluetooth panels for their
  cards; with them come power profiles, a DNS changer, Wi-Fi sharing and a
  speed test, none named in the description. *Check:* `bsdtar -xOf` the signed
  package's file, list its buttons and the commands behind them (`grep -n
  'onClicked\|command:\|execDetached\|bar.run'`), and put each that changes
  system state or reaches a network on the maintainer's list. Extends L-818
  and L-1125. *From:* #1024, round 67, 2026-11-24.
- **L-1165. A daemon's test that sets `HOME` for a scratch config also sets
  every `XDG_*` variable the code prefers over `HOME`, or it reads the
  tester's own files.** #1025's `test/dozed.sh` set `HOME`, the daemon reads
  `${XDG_CONFIG_HOME:-$HOME/.config}`, and on a desktop session 7 of 52 checks
  read the reviewer's real `~/.config/omamobile/`. *Check:* `grep -n
  'XDG_[A-Z_]*HOME' <the code>` against the variables the test exports; run
  the suite once with `XDG_CONFIG_HOME` set to an empty folder outside the
  scratch tree, once unset, and compare. Extends L-1034 and L-454. *From:*
  #1025, round 67, 2026-11-24.
- **L-1164. A value a backend adds to its answer is grepped for in the page
  before the code that computes it is reviewed.** #1022's `get` returns
  `active`, computed by a new name list of "real keyboards" and a `hyprctl -j
  devices` call at every read; `KeyboardPage.qml` never reads it, so the only
  effect of the code was a third keyboard rule against the maintainer's
  one-writer decision. *Check:* for each key in a backend's JSON
  (`out({...})`, `state()`), `grep -n '<key>' app/*.qml` on the head; a key no
  page reads is asked out with its helper. Extends L-983 and L-1094. *From:*
  #1022, round 67, 2026-11-24.
- **L-1135. A Dockerfile branch on a BuildKit automatic argument is read for
  what the legacy builder leaves in it.** #1016's `TARGETARCH` test picks the
  non-amd64 branch when the argument is empty, which `DOCKER_BUILDKIT=0` and
  older builders give, so an x86 machine would build the arm64 image. *Check:*
  `grep -n 'TARGET\|BUILDPLATFORM' docker/Dockerfile`, and for each test name
  the value when the argument is unset; prefer `dpkg --print-architecture` (or
  `uname -m`) inside the `RUN`, with a refusal for anything unplanned. Extends
  L-282 and L-783. *From:* #1016, round 66, 2026-11-23.
- **L-1134. A tile that toggles from another package's published state is
  walked with that package at main's version: does the second tap undo the
  first?** #996's tile sends `radio off` and then reads `modem.radio`, which
  main's sitd takes from the modem's indications and which didn't follow
  `AT+CFUN=0` on the 9a; with sitd 0.3.44 every tap would read "off" and send
  `radio off` again, so the radio could be turned off from the tile and never
  back on. Its test set the state file by hand. *Check:* for each
  `*-state.sh`/`*-action.sh` pair, find the writer of the field the state
  reads (`git grep -n '<field>' origin/main -- packages/<writer>`), run the
  action and then the state against what main's writer would publish after it,
  and ask for a guard keyed on a field only the new writer has, or a versioned
  `depends`. Extends L-911, L-616 and L-161. *From:* #996 with #995, round 66,
  2026-11-23.
- **L-1133. A new state-restoring action is checked for being idempotent: run
  it twice in the state it restores to.** #995's `radio on` calls
  `radio_back()` whatever the previous level was, so a repeat while IMS is
  registered withdraws and re-sends the registration. *Check:* for each new
  "after X comes back, set Y up again" hook, read the guard that decides
  whether X actually went away, and write the repeat case into the test.
  Extends L-757 and L-913. *From:* #995, round 66, 2026-11-23.
- **L-1132. A simulator change that makes the fake modem end bearers (or raise
  any new event) is run with a logging stand-in for `systemctl` first on
  `PATH`, because the real daemon's recovery paths call the host's systemd.**
  #995's `sit-sim` now ends every bearer at `AT+CFUN=0`, so `test_sim` reached
  `reconnect()`, which stops and starts `omamobile-sit-data.service` on the
  machine running the test; main's suite never got there, and
  `tools/phone-install-package` runs `check()` on a phone. *Check:* `grep -n
  'subprocess.run(\[.systemctl' <daemon>` for every recovery path a new
  simulated event can reach, then run base and head with `PATH=<logging
  stand-in>:$PATH` and compare the logs. Extends L-410, L-454 and L-681.
  *From:* #995, round 66, 2026-11-23.
- **L-1131. A test case that hides a stand-in to test "the program is missing"
  reaches the host's copy when the stand-ins sit in front of the host's
  `PATH`, and a package that depends on the program has it on every phone that
  runs `check()`.** #1014's "no wf-recorder" case hid its fake recorder; with
  any `wf-recorder` later on `PATH`, the script started it on the screen's
  output and the cleanup killed only the fake's path. *Check:* for every
  `hide`, `mv`, `rm` or `chmod -x` of a stand-in in a test, grep the package's
  `depends` for the program; if it is listed, put a stand-in "host" copy later
  on `PATH` and run the case, which must not start it. Ask for the program's
  path in a variable the test sets. Extends L-961 and L-454. *From:* #1014,
  round 66, 2026-11-23.
- **L-1130. An exception raised from a signal handler is caught by every
  `except Exception` in the code it interrupts, so a "handle SIGTERM like the
  normal exit" fix is read for those blocks.** #932's `Stop(Exception)` is
  swallowed inside the iio-sensor-proxy calls ("keep the last state"), and the
  tool runs on until SIGKILL. *Check:* `grep -n 'signal.signal' -A3` for a
  handler that raises, then `grep -n 'except Exception\|except:'` in the same
  module and ask whether each wraps a blocking call; prefer a `BaseException`
  subclass or a flag the loop reads. Extends L-734 and L-960. *From:* #932,
  round 66, 2026-11-23.
- **L-1111. A helper that replaces several "check, then read again" call sites
  is reviewed as a per-caller table of what a failed read decided before and
  after, and each caller gets two mutations: "ignores the result" and "goes on
  after the helper fails".** #969's four callers each had a different old
  shape (one with no check at all), and only the table showed that none got
  weaker; the two mutations per caller showed that each is held by its own
  test, not only the helper. *Check:* `git grep -n '<file>' <base> -- tools
  bin` for the old readers, one table row each, then `sed` the caller's `||
  die` into `|| var=` and its match into `if false`, and read the `not ok`
  line for that caller's name. Extends L-1097 and L-742. *From:* #969, round
  65, 2026-11-21.
- **L-1110. A pipe from a producer into a remote "unpack, then swap" is asked
  what the producer writes when it fails.** GNU tar exits 1 or 2 on a source
  file it can't read and still closes a valid, shorter archive, so the
  consumer's own exit status says nothing, and `pipefail` reports the failure
  only after the remote swap has happened: `tools/repo-push` would have
  replaced the phone's repository with a partial one and deleted the old copy.
  *Check:* `git grep -n 'tar c.* | .*ssh\|tar c.* | tools/phone-ssh' -- tools
  bin` for other pushes of this shape, and for each ask whether the receiving
  side replaces something on success; the fix is to finish and check the
  archive before the link is opened. Extends L-15. *From:* #965, round 65,
  2026-11-21.
- **L-1109. A measuring tool that takes its sleep inhibitor after its first
  readings measures whatever auto-sleep leaves.** #953's first run was
  suspended for four seconds during its first part and lost its Wi-Fi line to
  the sleep hook; the author found it in the journal only because we asked why
  one line was empty. *Check:* in any on-phone measuring script, find the line
  that takes the inhibitor and list every reading above it; ask for a suspend
  count over the whole run in the output (`/sys/power/suspend_stats/success`
  at start and end). Extends L-1013 and L-725. *From:* #953, rounds 63 and 65,
  2026-11-21.
- **L-1097. A hardening of one reader of a checked file is followed by a grep
  for the other readers of the same file after the same check.** #960 closed
  `fetch-published`'s read-after-check gap on `omamobile-revoked`;
  `signing_key_load`, `release-upload` and `repo-publish` keep the same
  `2>/dev/null` read that fails towards "not revoked". *Check:* `git grep -n
  '<file>' -- tools bin` and, for each reader, what a failed read decides;
  name the follow-up or a shared helper. Extends L-788, L-803 and L-716.
  *From:* #960, round 64, 2026-11-21.
- **L-1096. A test runner that ends in `exec` never runs its own `trap ...
  EXIT`, and a PR that calls it from a second path doubles the leftovers.**
  `test/lock-glance` makes a work folder, sets the trap, then `exec`s
  qmltestrunner, so each run leaves the folder; #957 added a second caller.
  *Check:* `grep -n '^exec \|trap .* EXIT' <runner>` for both in one script,
  and list `TMPDIR` after a run made with a scratch `TMPDIR`. Extends L-468
  and L-734. *From:* #957, round 64, 2026-11-21.
- **L-1095. A fix that stops a session service "so the other one gets there
  first" is run with the other one failing to start.** #763's `on` began
  stopping squeekboard before restarting fcitx5; under `set -e` a failed
  fcitx5 restart then ended the script with no keyboard and no message, where
  the previous head left the keyboard running. *Check:* for each new `stop X;
  start Y; start X` in a `set -e` script, run it with Y's start exiting 1 (the
  test's stand-ins usually allow it) and read the order log for X's start; ask
  for an EXIT trap set right after the stop. Extends L-1087, L-962 and L-733.
  *From:* #763, round 64, 2026-11-21.
- **L-1088. A fix that restores state wiring is reviewed for every consumer of
  the restored state, not only the symptom in the title.** #920 restores three
  properties to the 4.5 lock view to fix a stale battery level; the same
  properties gate the dark-touch rule (0029), the wake guard, the glance's
  return and the media ticker, so the merge changes what a touch on a dark
  locked phone does on every phone. *Check:* `grep -n '<each restored
  property>'` over the patched files of the real package, list each consumer
  and what it did while the value was stuck at its default, and ask for the
  one that changes user input on a phone. Extends L-535 and L-491. *From:*
  #920, round 63, 2026-11-20.
- **L-1087. A cleanup step added to an `off` path under `set -e` is placed, or
  guarded, so that its failure can't stop the rest of `off`.** #763's
  `remove_language` runs between "switch removed" and "daemons stopped"; with
  a `gsettings` that exits 1 the script ends there, and `status` says off
  while fcitx5 still holds the input method. *Check:* for each new command in
  a teardown path, run the path with that command's stand-in exiting 1 and
  list which later steps didn't happen; ask for the new step last or behind
  `|| warn`. Extends L-468 and L-733. *From:* #763, round 63, 2026-11-20.
- **L-1081. A change that swaps the key Back sends to one class of window is
  checked against the states of that window where the old key did something.**
  #582 sends Alt+Left to a browser instead of Escape; Escape also leaves
  fullscreen and closes in-page overlays, which the test plan (edges, dialog,
  keyboard) did not name. *Check:* list what the replaced key does in the
  target app besides the case the PR is about, and put each on the phone run.
  Extends L-160 and L-722. *From:* #582, round 63, 2026-11-20.
- **L-1069. A `Condition*=` turned into a waiting `ExecCondition=` makes the
  unit's start job last as long as the wait on every phone where the awaited
  thing never appears.** #903's 10 s wait is free on a normal boot, but on a 7
  Pro whose AoC start was skipped it holds `multi-user.target`, and the units
  ordered after it (`omamobile-boot-success`, the camera start), for 10 s.
  *Check:* list the unit's `WantedBy=` targets and `git grep -n
  'After=.*<target>'` over the device packages; name the phones and boots
  where the wait runs to its end; reproduce the line with `systemd-run --user
  -p ExecCondition=...` (it also shows whether systemd leaves the shell's
  `$(...)` alone). Extends L-467 and L-670. *From:* #903, round 63,
  2026-11-20.
- **L-1054. A redraw flag set on every loop pass is traced through the output
  that has its own wake-up source.** #771's countdown sets `dirty` each pass,
  meant for a 500 ms poll timeout; on DRM the page-flip event wakes the poll,
  so the loop runs at the flip rate, and the tests' memory output has no such
  event. *Check:* for each `dirty = 1` outside an event handler, list the fds
  in the `poll` set and ask which of them the draw itself makes readable.
  Extends L-454 and L-618. *From:* #771, round 63, 2026-11-20.

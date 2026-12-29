<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Claims and evidence (part 2 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1046. A comment or upgrade message that names another package's version
  or behaviour goes stale while the PR waits.** #440's "once omamobile-omarchy
  0.1.34 is installed: it writes the same line" described a plan for the 4.5
  port that landed differently (the port preserves the file and writes
  nothing). *Check:* `git grep -n '<package> [0-9]\+\.[0-9]'` in a PR's added
  lines, and read that package's file on main for the behaviour claimed.
  Extends L-463 and L-774. *From:* #440, round 63, 2026-11-20.
- **L-1043. When a contributor withdraws an earlier statement ("stock did
  boot" becomes "it did not"), the withdrawal is accepted on evidence the
  withdrawn event would have changed, and any capture the correction newly
  cites is asked into the record.** #203's correction rests on nine
  byte-identical partitions across the interval, which a stock boot can't
  leave, and on a capture the notes had never named. *Check:* list what the
  withdrawn event writes (stock: `efs`, `persist`, `modem_userdata`; a slot
  change: `devinfo`), find the before and after copies, and grep the old notes
  for each capture time the new text uses. Extends L-168, L-593 and L-592.
  *From:* #203, round 63, 2026-11-20.
- **L-1023. Evidence for a shared-package PR that is written into a sibling
  draft's notes lands only when the draft does.** #500's best record (the
  exact archive, kernel release, boot image hash) is in #714's `NOTES.md`;
  merged alone, #500 leaves main with the weaker entry and a thread comment.
  *Check:* for each run the PR's description cites, `git show <head>:<notes> |
  grep` its hash or date; if it is only in another open PR's head, ask for the
  section to move or say in the squash body where it is. Extends L-106 and
  L-201. *From:* #500 with #714, round 63, 2026-11-20.
- **L-1015. A matrix row whose features sit behind bring-up overlays is
  checked against the descriptor's `DTB_OVERLAYS`.** #931 claimed camera,
  torch, fingerprint and call audio "works" with an empty overlay list.
  *Check:* `grep DTB_OVERLAYS device/<x>/device.conf` beside `ls
  device/<x>/overlays`. Extends L-28 and L-438. *From:* #931, round 63,
  2026-11-20.
- **L-1011. A bring-up record that names a state for "the boot" is checked
  against every later sentence that needs another state.** #926's table ran
  with "the modem off for the boot", and its reset left "one unclean end
  counted", which needs the modem up. *Check:* list each state the record
  fixes per boot (modem, cable, charger, kernel) and grep the same section for
  consequences that contradict it; ask which boot each event was in. Extends
  L-313 and L-345. *From:* #926, round 63, 2026-11-20.
- **L-1009. Phone evidence gathered on another open PR's package with this
  PR's files copied over it fixes the merge order.** #921's runs were #864's
  0.2.11-1 plus its own files, the shared runner being #864's with #921's
  hunk. *Check:* grep the body for "copied over", "installed from #N" and
  "with this branch's files"; the tested combination is the one that may
  merge, in that order, or the head gets its own run. Extends L-646 and L-361.
  *From:* #921 with #864, round 63, 2026-11-20.
- **L-1006. A "verified on the published branch" default is checked against
  the newest release tag, because the declaration reaches every kernel.**
  #912's `auto-sleep-default` is installed unconditionally, while the fix it
  rests on (kernel #247) is in no `kernel-*` tag. *Check:* for each fix a
  default-on cites, `git -C <kernel> merge-base --is-ancestor <fix> $(git tag
  -l 'kernel-*' | tail -1)`; if it fails, the default waits for the tag or is
  gated on the kernel, and the README names the minimum kernel. Extends L-774
  and L-444. *From:* #912, round 63, 2026-11-20.
- **L-999. "Stock does this in its thermal HAL too" is checked in Google's
  public thermal configuration for the device, sensor by sensor.** #946 capped
  clocks at 60 C on the SoC zones; `device/google/shusky`'s
  `thermal/thermal_info_config_husky.json` throttles from `VIRTUAL-SKIN-*`
  sensors at 37 to 55 C and gives `BIG`, `MID`, `LITTLE` and `G3D` no
  threshold at all, so the claim held for "in userspace" and not for the
  sensor or the number. *Check:* fetch the file from the device's repository
  on android.googlesource.com (`?format=TEXT | base64 -d`; strip `//` comments
  before parsing), list each sensor's `HotThreshold` and `BindedCdevInfo`, and
  compare the PR's sensor and threshold with the one stock binds to the same
  cooling device. Extends L-61 and L-113. *From:* #946, round 63, 2026-11-20.
- **L-981. A phone run on a local build that combines several open PRs under
  a made-up version is credited per file, and the made-up version is a
  follow-up for that phone.** #866's run used "omamobile-settings 0.1.7"
  carrying #629, #630 and #892; its backend and unit are this PR's alone, so
  the results stand, but the page ran with another PR's runner, and pacman
  will not replace 0.1.7 with the published 0.1.4. *Check:* `git diff <tested
  commit> <head>` for the files the run exercised; list which shared files
  (the runner, `Main.qml`) came from other PRs; and tell the contributor how
  the phone gets back onto published packages. Extends L-358, L-361 and L-755.
  *From:* #866, round 63, 2026-11-20.
- **L-980. "Needs release N or later" for a tool with its own releases names
  the tool's version as well.** #843 ties three installers to release
  2026.11.15; a manifest format that fails closed means the app's published
  v0.1.0 can't install the next release format, and nothing in the sentence
  says so. *Check:* for each front end a docs line names, compare its newest
  tag's date with the commit that added the format it must read (`gh release
  view`, `git log -1 --format=%cI -- <manifest parser>`). Extends L-640.
  *From:* #843, round 62, 2026-11-18.
- **L-979. A docs PR on hold "until X ships" is reviewed against the plan for
  X, sentence by sentence, each round it stays open.** #843's table is true of
  today's releases and wrong in five places for the first running-slot
  release, the event it waits for; one row names, as the app's only supported
  phone, the phone the new installer will stop on. *Check:* for a held docs
  PR, find the plan of what it is held for (`git grep -l '<the feature>'
  origin/main -- docs/*PLAN.md`), list each added sentence with the plan
  section that keeps or breaks it, and say whether it merges now as interim
  text or is rewritten at the event. Extends L-774 and L-519. *From:* #843
  with ACTIVE-SLOT-PLAN, round 62, 2026-11-18.
- **L-945. A merge that waits for "X is in a published package" is checked
  against the published index, not against X's merge.** Kernel #259 waits for
  device-panther 0.1.17 to be published; #827 merged at 02:06Z, and 13 hours
  later the development index was still the one from the morning before, with
  0.1.16. *Check:* fetch `<channel>/aarch64/omamobile.db` into an empty
  scratch folder, `bsdtar -tf` it for the package, and read the
  `Last-Modified` header; say the date in the review. Extends L-259 and L-590.
  *From:* #788 with #827 and kernel #259, round 61, 2026-11-18.
- **L-943. A firmware map "following the DTS" is checked against
  `firmware-name` on the published branch and through the driver that builds
  the request.** #714's `extract-vendor-firmware -d dipper` staged into
  `qcom/sdm845/dipper/` while `github/omamobile` asks for
  `qcom/sdm845/Xiaomi/dipper/`, and the README repeated the tool's paths as
  the DTS's. On #917, btqca prefixes `qca/` to the DT's name and takes the
  rampatch from its own table unless a second name is given, so two files
  staged at the DT's literal path would never be opened; two more had no
  `firmware-name` at all. *Check:* `git grep -n firmware-name github/omamobile
  -- arch/arm64/boot/dts/<vendor>/<board>*` next to the tool's `MAP`, then
  read the driver's `snprintf`/`request_firmware` for that property and its
  default when the property is absent. Extends L-149, L-187 and L-242. *From:*
  #714, round 61; #917, round 63, 2026-11-20.
- **L-941. A draft kernel PR that says "nothing was built from this commit"
  is checked against the device's notes on omamobile's main, and a commit
  they pin is compared with the head by blob.** Kernel #249's body disclaims
  any test, while `device/dipper/NOTES.md` records two RAM boots of the same
  node and pins the PR at an older head; the dtsi blob was identical, so the
  evidence carries and the message can cite it. *Check:* `git grep -n
  '#<N>\|<file>' origin/main -- device/<codename>` in omamobile, then
  `git rev-parse <pinned>:<file> <head>:<file>`. Extends L-106, L-373 and
  L-131. *From:* kernel #249, round 61, 2026-11-18.
- **L-939. An Omarchy patch tested on a phone that has not yet updated is
  evidence for the legacy family, and a copy in `legacy-4.0.6/` is the sign.**
  #879's run was on Omarchy 4.0.6-1 six days after stable moved to 4.5; the
  4.5 patch that reaches release phones had not run anywhere. *Check:* read
  `pacman -Q omarchy` in the PR's evidence against `rootfs/packages.pinned`;
  any new file under `legacy-4.0.6/` is checked against AGENTS' rule for that
  directory, and the 4.5 copy gets its own run. Extends L-555 and L-361.
  *From:* #879, round 61, 2026-11-18.
- **L-929. A data file's licence is read at the commit the PKGBUILD pins, not
  on the default branch, and again when the pin moves.** #888's word list came
  from a repository whose README said CC-BY-SA-3.0 at the pinned 2019 commit
  and 4.0 from 2020; the PR cited 4.0. The pin then moved to the first commit
  that states 4.0, and the unchanged sha256 was the proof that only the
  provenance changed. *Check:* fetch the README or LICENSE and the file at
  `<pinned commit>` into an empty scratch folder, grep the licence sentence
  and compare the sum with the PKGBUILD's; when the cited licence appears only
  later and the bytes are equal, ask for a pin at a commit that states it.
  Extends L-221. *From:* #888, rounds 61 and 62, 2026-11-18.
- **L-928. A patch that rewrites an upstream file is grepped for removed
  copyright and author lines.** #888's patch 0005 replaced most of a GPL file
  and dropped its three notices while 238 lines of the original remained.
  *Check:* `grep -n '^-.*\(Copyright\|Author\|SPDX\|based on\)'
  patches/*.patch`; any hit is a request to keep the notice and add to it.
  Extends L-62 and L-221. *From:* #888, round 61, 2026-11-18.
- **L-918. A contributor's incident log is read for what it says about a
  claim we published.** #881's log shows the network ending the IMS bearer
  with the internet one; the 2026.11.15 release notes say calls and texts "use
  a separate connection, which didn't drop". *Check:* `git grep -n -i
  '<subsystem>' docs/release-notes/<latest>.md docs/DEVICES.md` for sentences
  the new evidence contradicts, and put them in the maintainer's list. Extends
  L-654 and L-433. *From:* #881, round 61, 2026-11-18.
- **L-915. A timed client run that returns nothing is not yet a failure or a
  pass: the timeout is compared with the receiver's recorded cold start.** On
  #864 two of five 40 s `where-am-i` runs were empty, where the sibling PR
  records a cold first fix of about 55 s on the other phone of that model.
  *Check:* find the device's time to first fix in its plan or the sibling
  thread; ask for the empty cases again with a wait above it and the daemon's
  log for that window, before the title's claim is called shown or broken.
  Extends L-440 and L-482. *From:* #864 with #863, round 61, 2026-11-18.
- **L-914. A notes entry that names a package by a version an open PR claims
  is checked against the merge order.** #846's MODEM-PLAN says
  "omamobile-modem-sit 0.3.44, #837's branch" while #881 was about to take
  0.3.44. *Check:* for each unmerged version a record cites, list the open PRs
  claiming it and ask for the commit id beside it. Extends L-774 and L-426.
  *From:* #846 with #837 and #881, round 61, 2026-11-18.
- **L-869. A percent-per-time figure that disagrees with the measured current
  is settled by integrating the current column, and the result is read against
  every rule that uses the percentage.** On kernel #267, 7 % in 18 minutes was
  103.6 mAh, 2 % of the pack: the gauge's percent runs ahead near full, which
  is the input of the PR's own "recharge at 95 %" rule. *Check:* `awk` the
  posted log (trapezoid over `current_now`), compare with the `capacity`
  deltas, and grep the diff for uses of `POWER_SUPPLY_PROP_CAPACITY`. Extends
  L-397. *From:* kernel #267, round 61, 2026-11-18.
- **L-855. "The guard in this tree already covers it" is checked on main and
  in the open PRs before the question it comes with is answered.** Kernel
  #260's reply asked to enable the eMMC because the guard "already walks
  mmcblk"; main's `initramfs/init` has no `mmcblk`, and no PR carries one.
  *Check:* `git grep -n '<mechanism>' origin/main -- initramfs` and `gh pr
  list --search '<device>'`; if it is only in the contributor's tree, the
  answer is "send it first". Extends L-201, L-601 and L-321. *From:* kernel
  #260, round 60, 2026-11-17.
- **L-851. A test note stamped on every commit of a series is checked against
  which commits existed when the kernel was built.** Kernel #202's
  `Tested-on:` line named a release built from `61e15599a196` and was also on
  the two commits made after it, one of which changes a command sequence.
  *Check:* `git merge-base --is-ancestor <commit> <tested id>` (or `git diff
  <tested id> <head>` per file) for each commit that carries the note. Extends
  L-341 and L-379. *From:* kernel #202, round 60, 2026-11-17.
- **L-841. A count of sightings ("the one case seen", "every") in a commit
  message or a plan is compared with the linked issue at review time, not at
  writing time, and again at each later push.** Kernel #261 was written on
  11-15; issue #169 gained a second phone on 11-16, which also showed the
  condition is not "every flat boot". Round 60 caught it in the commit message
  and not in #815's plan beside it, whose third commit still said "the one
  instance" and whose last runbook step rests on it. *Check:* for every
  `Link:` or cited issue, `gh issue view N --json comments` filtered to
  comments newer than the text's date; for each count word find the comment
  that confirms or breaks it, and re-read every step whose Pass rests on it.
  Extends L-266, L-723 and L-774. *From:* kernel #261, round 60; #815 with
  issue #169, round 62, 2026-11-18.
- **L-835. A cell that says "public node disabled" is checked for the node on
  the published branch, not in the pull request that proposes it.** #871
  called kernel #242's node "public" while #242 was open, and named an enable
  overlay that is in no pull request. *Check:* `git grep` the node's
  compatible in the board file on `github/omamobile`, `gh pr view` the kernel
  PR's state, and `git ls-tree` the device's `overlays/` on main and the
  author's open heads for each overlay a note names. Extends L-561 and L-774.
  *From:* #871, round 60, 2026-11-17.
- **L-832. A fix branch's "one commit on the published branch" is counted from
  the release the phone runs.** #815's test kernel was called the fix alone;
  its base is seven commits past `kernel-2026.11.15`, one of them in a driver
  the 7 Pro binds. *Check:* `git log --oneline <release tag>..<fix>^`, and
  list what touches a reference-phone driver in the runbook's push step.
  Extends L-273 and L-646. *From:* #815 with kernel #261, round 60,
  2026-11-17.
- **L-826. A bring-up overlay's "the driver is blacklisted" is checked against
  which package carries the blacklist and whether that phone installs it.**
  #861's `gnss.dtso` leans on omamobile-gnss's `blacklist bcm4775x_gnss`;
  panther's image and device package install no omamobile-gnss, so the promise
  held only on the tester's phone. *Check:* `git grep -n "blacklist <module>"
  origin/main -- packages`, then the device's `ROOTFS_PACKAGES` and its device
  package's `depends=`; if neither brings the package, the notes name it as a
  step before the first boot. Extends L-387, L-402 and L-442. *From:* #861,
  round 60, 2026-11-17.
- **L-824. A sibling device's plan that explains or contradicts an AGENTS
  gotcha about the reference phone is listed for the maintainer, with the run
  that would settle it.** #852 traces early RTC wakes to stale S2MPG12 reads
  (kernel #201) while AGENTS still calls the 7 Pro's early wakes unexplained,
  shows "Wi-Fi stays connected across s2idle" to be a disassociate and rejoin
  there, and prices the keep flag at 52 mA. *Check:* `grep -n` AGENTS section
  4 for each mechanism a device plan explains (the PMIC, the driver, the flag)
  and name the 7 Pro run in the review's notes. Extends L-492 and L-657.
  *From:* #852, round 60, 2026-11-17.
- **L-823. A status line that quotes several measured numbers is checked for
  the condition each was measured under.** #852's "284 mA at 2028 MHz, 184-200
  mA at 1014 MHz, 52 mA more with Wi-Fi kept" set a Wi-Fi-kept figure beside
  Wi-Fi-unloaded ones, doubling the apparent gain of the bus rate; the body
  copied it. *Check:* for each number in a status line, find its results table
  and write down every setting that differs between the runs being compared;
  the line carries them. Extends L-529 and L-438. *From:* #852, round 60,
  2026-11-17.
- **L-821. A fix for "the setting only applies after a restart" is read one
  layer down before the workaround or its patch header is accepted: the
  component's bindings, the library's setter, and the first statement where
  the working path and the failing path differ.** #866 and #879 blamed
  Omarchy's idle service; it only binds `IdleMonitor.timeout`, and the
  workaround (off, then on) differs from the failing path in one thing inside
  Quickshell: the notification pointer passes through null, where a
  replacement object at the same address is an equal value and never notifies.
  *Check:* find the status IPC that prints the live value (`omarchy-shell idle
  status`) and ask for it before and after the write; fetch the library at the
  packaged commit, find the setter both paths share, and ask for its debug log
  (`QT_LOGGING_RULES=<category>.debug=true`). Extends C-30, L-204 and L-652.
  *From:* #866, round 60; #879, round 61, 2026-11-18.
- **L-820. "logind refuses because the app is outside a session" is checked
  against `session/auto`.** `brightnessctl` calls `SetBrightness` on
  `/org/freedesktop/login1/session/auto`, which logind resolves to the user's
  display session for a caller without one; a refusal points at a caller
  inside another session (an SSH login), that is, at how the test was
  launched. *Check:* `strings /usr/bin/brightnessctl | grep login1`, and
  `systemd-run --user --pipe busctl get-property org.freedesktop.login1
  /org/freedesktop/login1/session/auto org.freedesktop.login1.Session Id`
  (read-only); ask how the app was started before accepting a session
  workaround. Extends L-29 and L-46. *From:* #866, round 60, 2026-11-17.
- **L-811. A stage recorded as "passed" is laid against every clause of its
  Pass line, and a stop rule written as "any X error" against the lines the
  run logged and kept going through.** #835's H1 passed on its kernel criteria
  with three of its listed after-checks not done, and logged a UFS `dme-set`
  failure line under stop conditions that begin "any UFS error"; the line is
  benign (the 9a's plan has it on every healthy wake), but the plan didn't say
  so. *Check:* split the Pass line at its semicolons and tick each clause
  against the result; grep the result paragraph for `failed\|error` and match
  each hit to a stop condition or to a sentence that excuses it by name, with
  the sibling plan that records it (`git grep -n '<line>' origin/main --
  device/`). Extends L-435 and L-756. *From:* #835, round 60, 2026-11-17.
- **L-810. A phone test of a packaged drop-in starts with the merged view,
  because a hand copy of the same name in `/etc` silently replaces the
  package's file.** On #806 the contributor's 8 Pro had
  `/etc/systemd/sleep.conf.d/10-omamobile.conf` from an earlier experiment;
  with it in place the test would have "passed" on the old settings. *Check:*
  when asking for a phone run of any `/usr/lib/systemd/*.d`, `modprobe.d`,
  `udev/rules.d` or NetworkManager `conf.d` file, ask first for
  `systemd-analyze cat-config`, `modprobe -c` or `NetworkManager
  --print-config`, and for `pacman -Qo` on every file it lists under `/etc`;
  pass the finding on to the device's other owners. Extends L-362 and L-46.
  *From:* #806, round 60, 2026-11-17.
- **L-802. A fix "tested on the phone" by swapping a file into the extracted
  image by hand has not run its own code path.** #863's stub was copied over
  the image's library, and the new function ran once inside a live namespace;
  the profile's start, where the function sits under `set -e` before cbd,
  never ran with it. *Check:* for a profile or runner change, ask which
  invocation executed the new lines (the unit's start, or a hand call), and
  whether the hand-modified image was restored before the run that counts.
  Extends L-361 and L-436. *From:* #863, round 60, 2026-11-17.
- **L-801. A sleep series is described by what ended each sleep and how long
  it was, and it counts only for the path that was run.** #846's 86 of 86 were
  all modem wakes within 29 s, while the failures being closed came on
  RTC-woken sleeps of 120 s with the modem off; its later 300 of 300 held four
  wakes on the touchscreen's interrupt with nobody at the phone; #912's 470
  sleeps were `systemctl suspend -i` with 60 s alarms, for a default that
  enables sleeps of hours with no alarm. *Check:* ask for `pm_wakeup_irq` (or
  sleepd's "woken by" line) and the length per cycle next to any "N of N
  woke"; name the command, wake source and length range of the path the change
  turns on, and find rows with those on the same kernel and package; for a
  source that isn't the test's own, `git log -S` when it became a wake source
  and name the PR that would make it a default. Extends L-345, L-482 and
  L-625. *From:* #846 with #758, rounds 60 and 61; #912, round 63, 2026-11-20.
- **L-800. When a cell's "works once X" condition is met, the new word is
  still read against the legend, the diff against the caveats it drops, and
  any "that belongs to the other cell" against the other cell.** #846 moved
  the 9a's Suspend to "works" on the condition main had written, but the
  legend's "works" means on by default and the same cell says auto-sleep ships
  off; the rewrite dropped "sleep tests stay attended" while AGENTS' rule
  stands, and sent two SoC hangs to the Modem cell, which the PR doesn't
  touch. *Check:* read the legend line for the proposed word against the
  cell's first clause, `git diff --word-diff` the cell for removed "so ..."
  clauses that restate a standing rule, and grep the named cell for each fact
  a "see" hands it. Extends L-66, L-132 and L-751. *From:* #846, round 60,
  2026-11-17.
- **L-792. A docs link into another repository is opened and its first screen
  read.** #843 links the installer app's `docs/INSTALL-APP.md` as "how to
  install it"; that page opened with "Not published yet. No download of the
  installer exists", two days after its v0.1.0 was published. *Check:* for
  each link a docs PR adds to a sibling repository, `gh api
  repos/<r>/contents/<path> --jq .content | base64 -d | head -20`, and `gh
  release view` for any release it names (draft, assets); the sibling's fix
  merges first. Extends L-774 and L-201. *From:* #843, round 60, 2026-11-17.
- **L-775. A new modem request's payload is compared with the research notes
  and the sibling ports' plans before it is called "qualified".** #669 sends
  SET_MODEM_CONFIG 0 as "single modem", while MODEM-SIT-RESEARCH reads the
  byte as the stack count and raven's plan records stock sending 1. *Check:*
  `git grep -n '<request name>\|<id>' origin/main -- device/` for every SIT
  id a PR adds to the allow-list, and lay the PR's bytes next to each
  recorded value. Extends L-61 and L-544. *From:* #669, round 52, 2026-11-11.
- **L-774. A docs line that names another PR's or the kernel's state is
  checked against that state at merge time, in both directions, and main is
  grepped for a PR's number before it is closed.** #98's "not yet in a
  published kernel" went wrong once `kernel-2026.11.08` took the commit; #505
  calls kernel #220 "in review" though our order merges #220 first; DEVICES.md
  still says "in review (#25)". *Check:* `git -C <kernel> log <newest kernel-*
  tag> --oneline --grep '<subject>'` and
  `packages/linux-omamobile/prebuilt/SOURCE`; `git grep -n '#<N>\|pull/<N>'
  origin/main -- docs README.md device`. Extends L-28 and L-645. *From:* #98,
  #505, #25, round 52, 2026-11-11.
- **L-751. A notes PR that turns an open question into a result is diffed for the caveat it removes.** #650 replaced "larger than the glass, so no size goes into the board file yet" with "the board file carries it"; the removed half was the reason the value had been held, and it still applied. *Check:* `git diff origin/main <head> -- device/<x>/NOTES.md | grep '^-'`, and for every removed "so … not yet" sentence find the line that answers it. Extends L-339 and L-486. *From:* #650 with kernel #241, round 51, 2026-11-11.
- **L-750. A provenance clause added to a results sentence is read for which run the remaining numbers belong to.** #655 put "the report pasted on #453 is from a later boot" in front of "every required check ok, … hottest zone 54 C", which were the lost run's figures; the pasted report reads 51 C. *Check:* after any "this came from another run" edit, compare each number left in the sentence with the cited report. Extends L-648 and L-313. *From:* #655, round 51, 2026-11-11.
- **L-749. When a fix makes a silent path audible, every trigger of that path is listed, and a proof by a stand-in event names which trigger it used.** #389's crash notice had never reached a session, so nobody saw that the watcher takes the same branch on a clean stop; the contributor proved the fix with a stop, and the proof was the bug: "The modem crashed" on every deliberate stop. *Check:* read the condition that fires the notice and list the ordinary events that satisfy it (stop, reboot, suspend); ask for the marker that tells them apart. Extends L-564 and L-298. *From:* #389 with issue #532, round 51, 2026-11-11.
- **L-748. On a rebase-merged PR, test claims are read in the commit messages and compared with the description.** Kernel #242's description reported a hardware run that two of its commit messages said had not happened ("has not been exercised on hardware"); the description never lands, the messages do. *Check:* grep each commit body for "not exercised", "untested" and "tested", set it against the description's test section, and ask for one account with the kernel release. Extends L-341 and L-29. *From:* kernel #242, round 51, 2026-11-11.
- **L-747. An A/B run on local plugin copies is void unless the shell was restarted between the sides.** The shell's local-plugin reload keeps the component it compiled first (AGENTS "Quickshell plugins"), so #658's first measurements compared a switcher with itself; the author withdrew them. *Check:* for every on-phone comparison of two plugin versions, look for `omarchy-restart-shell` before each run in the description, and ask when it's missing. Extends L-392. *From:* #658, round 51, 2026-11-11.
- **L-746. A no-wake reported from the laptop side is not a data point until that boot's journal shows what started the sleep.** From the laptop, a sleep with no alarm and a hang look the same: on kernel #224 a silent USB link at the 94th sleep was reported as the hang and corrected eight hours later, when the journal showed `omamobile-sleepd` putting a dark resume back to sleep with no alarm armed. *Check:* ask for the boot's last `PM: suspend entry` with the requester's line before it, whether auto-sleep was on and whether a block inhibitor was held between cycles; hold the count until then. Extends L-345. *From:* kernel #224 with #659, round 51, 2026-11-11.
- **L-724. A contributor's test table is read with its screenshots, and each
  row for whether its fixture could show the failure.** #553's "hardware test"
  was simulated touch (uinput), said only in the images; "drag from the last
  network scrolls" ran with three networks, where nothing scrolls; and its two
  fails started on the home pill, outside the surface under test. *Check:*
  open one image per kind of scenario, name the state that would make the bug
  visible and whether the picture shows it, and find which surface owns the
  touched pixels before blaming the PR. Extends L-29 and L-454. *From:* #553,
  round 50.
- **L-723. Before a long-running plan PR merges, its "what is left" list is
  read against today's merges and the author's other threads, though no round
  diff touches it.** #409's list still said a hook "waits for its merge" (#591
  had merged that day) and that sleep with the modem up was "never run with
  the fixes", while the author's #601 recorded 25 such requests. *Check:* `gh
  pr view` each PR an item names, and search the author's open PRs and issues
  for each item's subject. Extends L-559 and L-435. *From:* #409 with #601,
  round 50.

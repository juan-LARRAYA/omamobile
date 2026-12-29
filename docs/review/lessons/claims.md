<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Claims and evidence (part 1 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1413. A fix's "the old code did X" is checked on main before the fix is
  judged.** *Why:* #1565 described a one-time connector check that existed only
  in the author's local package. Against main, the change removed an
  unconditional start. *Check:* `git log -S'<the old expression>' origin/main
  -- <file>`, then run main's and the head's function on the same fake,
  including the case where the awaited thing never comes. *From:* #1565, round
  98, 2026-12-24.
- **L-1412. A bring-up record is searched for disassembly of proprietary files,
  not only for blobs.** *Why:* #1002 went through many rounds before a review
  noted that parts describe behaviour read from a disassembled HAL; the
  maintainer confirmed on 2026-12-24 that describing behaviour is fine, while
  copied code is not. *Check:* `grep -rn -i 'disassembl\|decompil' device/<x>`;
  for each hit name the file, say whether it is GPL or proprietary, and confirm
  that only behaviour is described. Extends L-579. *From:* #1002, round 98,
  2026-12-24.
- **L-1411. The licence of a new upstream is checked against its own file
  headers for "port of" and "based on".** *Why:* linux-auto is labelled MIT and
  one header names a GPL-3.0 project as its origin. *Check:* `grep -rn -i 'port
  of\|ports \|based on\|same flow as' <source>`, then the named project's
  licence with `gh api repos/<r> --jq .license.spdx_id`. *From:* #1576, round
  98, 2026-12-24.
- **L-1410. A program a PR drives is checked against that program's own
  `--help`.** *Why:* 27 passing tests asserted `--output-file`, an option
  voxtype's `record start` doesn't have. *Check:* run `<program> <subcommand>
  --help` for each option in the argument list. Extends L-737. *From:*
  omamessages #8, round 98, 2026-12-24.
- **L-1409. A sleep count is evidence only for the state the device slept in.**
  *Why:* on kernel #451, 2,233 s2idle entries ran with the NFC adapter powered,
  while the series changes what happens when it is powered off and on. *Check:*
  ask which state the changed code runs in, and count only the cycles that pass
  through it. *From:* kernel #451, round 98, 2026-12-24.
- **L-1408. A claim "the vendor's GPL source has this rule too" is checked
  clause by clause, separating what one function does from what the author
  combined.** *Why:* on kernel #267 five of six clauses are single lines in
  Google's file, while "a DONE that isn't full gets a restart" only follows
  from three functions and a caller. *Check:* fetch the named file and branch,
  note its licence and sha256, and make a table of clause, function and line.
  *From:* kernel #267, round 98, 2026-12-24.
- **L-1407. A results section headed "passed" is read against the plan's own
  per-step checks, not only its counters.** *Why:* #1567's heading said passed
  while its last line said the plan's UFS check wasn't recorded. *Check:* list
  each Pass item of the plan's stage and find it in the new section; a missing
  one changes the heading. *From:* #1567, round 98, 2026-12-24.
- **L-1406. "Program X reads attribute Y first" is checked in X's source for
  the branch that decides it.** *Why:* k#480 said UPower reads `power_now`
  first; it does only when `charge_full` doesn't read. *Check:* read UPower's
  `up-device-supply-battery.c` at the version Arch ships, for the `units`
  choice and the rate for each. *From:* kernel #480, round 98, 2026-12-24.
- **L-1372. "Published under Apache-2.0" for a phone's numbers is checked file
  by file.** *Why:* on #636 one of two cited sources is in AOSP with the header
  and the other wasn't found there. *Check:* open each cited file at a named
  revision; for one that isn't there, ask where it came from (§7 on tuning
  files). *From:* #636, round 97, 2026-12-23.
- **L-1363. "Built on x86_64" is read together with the container it was built
  in.** `tools/build-packages` runs an arm64 container, so a build "on x86_64
  in the container" is the emulated build; our review first noted it as a
  native one. *Check:* `grep -n -- '--platform' tools/build-packages`, and
  whether the result installed on an Arch Linux ARM root. *From:* #936, round
  96, 2026-12-23.
- **L-1362. A device's matrix cell is also checked against that device's own
  ROADMAP.md.** *Why:* #1549 updated DEVICES, NOTES and GNSS-PLAN, while
  `device/husky/ROADMAP.md` still said "no" and "none of its stages has run".
  *Check:* `git grep -n '| <Subsystem> |' <head> -- 'device/<codename>/*.md'`
  for each cell a PR changes. Extends L-132 and L-107. *From:* #1549, round 96,
  2026-12-23.
- **L-1342. A new use of a reference link is checked for where the label
  points.** *Why:* the new text named the v4 tag and its label opened v3.
  *Check:* for each `[text][label]` a diff adds, read the label's definition.
  *From:* #1544, round 95, 2026-12-22.
- **L-1341. When a claim is corrected in the commit message, the same claim is
  grepped in every file of the diff, shipped config included.** *Why:* #1530
  replaced "Stock retries" in the message and the code comment, and left "as
  stock does" in `modem-sit.conf`, the one copy an owner reads. *Check:* `git
  diff <base>...<head> | grep -n -i '^+.*<the withdrawn words>'` after each
  reworded claim. Extends L-545. *From:* #1530, round 95, 2026-12-22.
- **L-1309. A run of diagnostic boots chasing an intermittent fault is asked
  for a stopping point and for where the fault last appeared.** In #1002, 13
  instrumented fixture boots (v81 to v92) caught no timeout inside their
  traces, while both startup failures of that day happened in the
  uninstrumented backup rescue and the one shutdown timeout came after its
  trace had closed. *Check:* tabulate the trials since the last round with
  "fault seen" and "was the tracer in that boot"; if the faults fall in the
  boots without the tracer, say so, and count the slot tries and stock boots
  each capture costs. *From:* #1002, round 94, 2026-12-21.
- **L-1308. A kernel tree named by commit ranges is checked hash by hash
  through the API before "the tree is named" counts as met.** *Why:* #1455
  answered "which tree?" with nine ids. Five exist in neither repository,
  because the stacked PRs were force-pushed and one commit was never pushed, so
  nobody can rebuild the kernel behind the evidence. *Check:* `gh api
  repos/<r>/commits/<id> --jq .sha` for each id, in our repository and the
  author's fork; for the missing ones, ask for a pushed branch or tag. Extends
  L-65 and L-1105. *From:* #1455, round 94, 2026-12-21.
- **L-1307. A "not enabled by the package" sentence is checked in the package's
  `install`, unit by unit.** *Why:* #1526 put the sensor proxy in one sentence
  with two units that really are off, while the sensors package ships a wants
  link. A setup script that enables all of them hid the difference. *Check:*
  `git grep -n 'wants/<unit>' origin/main -- packages/*/install` for each unit
  the sentence names. *From:* #1526, round 94, 2026-12-21.
- **L-1282. A "the run's build is byte for byte this PR" claim is checked over
  every file the feature ships, not only the ones the claim names.** #931's
  §8.5 named the bridge, the runner and the shell plugin, all identical at the
  head; the same feature's `modprobe.d` options file lacked the
  `app_signed_names` line that kernel #283's driver needs, so the run had been
  on a driver without that check. *Check:* list the feature's files at the
  head (`git diff --name-only origin/main...<head> | grep <feature>`), `git
  rev-parse <tested commit>:<f> <head>:<f>` for each, and for any difference
  name the behaviour it changes on each kernel the PR pairs with. Extends
  L-131, L-646 and L-981. *From:* #931, round 73, 2026-11-29.
- **L-1281. A firmware-name choice justified by "the vendor's value means X"
  is read against the vendor's search loop, not only its table.** #1161's
  comment said Google's `"NA"` SKU is the no-SKU value; `dhd_custom_google.c`
  defines no-SKU as `"DEFAULT"`, and the choice was right only because
  `dhd_get_platform_naming_for_nvram_clmblob_file()` tries the chip names
  before the SKU-only one. The order also names the one fact still open (a
  `_<chip>_<rev>` file would win). *Check:* fetch the vendor's naming function
  on the device's branch, write out every candidate name in the order it is
  tried for the phone's SKU and revision, and ask for the image's listing of
  the names that would come first. Extends L-374 and L-943. *From:* #1161,
  round 72, 2026-11-29.
- **L-1280. A UI sentence that states what the system does is checked against
  the system on main, and ordered after the PR that makes it true.** #1148's
  heading says the DNS choice covers cellular, which on main is true of the
  chosen provider and false of the carrier's server, still asked in the clear
  until #1147 merges. *Check:* for each label or help text a PR adds that
  names a behaviour ("covers", "always", "never", "only"), find the code on
  main that does it and the open PR that changes it (`gh pr list --search
  '<the noun>'`), and write the merge order into both reviews. Extends L-1183
  and L-774. *From:* #1148 with #1147, round 71, 2026-11-28.
- **L-1279. A contributor's accidental "without the fix" run is read as
  evidence about main, and the review says which phones main leaves in that
  state.** #837's author ran a build without the branch for three days and
  recorded mobile data down for up to a night after IPv6-only reconnects; the
  PR had been read for two rounds as a fix for the 9a, while main keeps such a
  bearer on every phone that runs sitd, the 7 Pro included. *Check:* for any
  "without it" report, find the code on main that produces the failure (`git
  grep -n '<the log line>' origin/main`), list the device packages that start
  that daemon, and move the PR's pending run up the maintainer's list
  accordingly. Extends L-1128 and L-1235. *From:* #837, round 71, 2026-11-28.
- **L-1278. A driver-specific meaning of "0" in a radio limit is read in that
  driver before a "0 clears it" step is accepted.** #931's SAR daemon gives
  Wi-Fi back with `iw ... set sar_specs power 0:0 1:0`; in ath10k that is "no
  limit" only because `ath10k_mac_txpower_recalc()` tests `if (connected &&
  ar->tx_power_2g_limit)`, while nl80211 itself treats the value as a power in
  0.25 dBm. *Check:* for every "write 0 to undo" against a kernel interface,
  `git grep -n '<limit field>' drivers/<the phone's driver>` and read the test
  that applies it; name the drivers on which 0 would mean the lowest setting.
  Extends L-61 and L-542. *From:* #931, round 71, 2026-11-28.
- **L-1237. A descriptor set to `ram-only` turns "later writes go through the
  project's tools" into "no tool will write it", and the review says so.** On
  #993 the decision asked for project tools for every later `boot`/`userdata`
  write, while `bin/omamobile` refuses `initramfs-config`, `images`, `flash`
  and `push` for `BOOT_METHOD=ram-only` (lines 640, 691, 908, 1282, 1348).
  *Check:* for a device whose notes promise tool-only writes, `DEVICE=<x>
  bin/omamobile initramfs-config <scratch>` and grep `bin/omamobile` for the
  method's refusals; name the descriptor change that turns the tools on and
  what the owner uses until then. Extends L-1029 and L-82. *From:* #993, round
  69.
- **L-1228. A soname-rebuild PR is checked against the issue tracker and every
  channel the old build is on, not only the channel the description names.**
  #1124 missed #1098, which showed stable phones blocked; merging feeds
  development only. *Check:* `gh issue list --search '<library>'`, then
  `bsdtar -tf` each channel's `omamobile.db` for the old version. *From:*
  #1124, 2026-11-27.
- **L-1227. A fix that seeds an upstream tool's state file is checked by
  running the upstream tool on every content the seed leaves alone, not only
  on the content it writes.** #1045 seeds Omarchy's per-source profile file
  only when it is empty, and Omarchy's `omarchy-powerprofiles-set` falls back
  to Performance on AC for any value that isn't a profile name, so a non-empty
  but unusable file keeps the behaviour the seed exists to prevent. *Check:*
  extract the upstream script from the signed package, run it under `env -i`
  with stand-ins for each file state (missing, empty, the seeded value, a
  stale or malformed value, the owner's choice) and tabulate what it picks;
  ask the seed to test for the values the reader accepts. Extends L-1184 and
  L-716. *From:* #1045, round 69.
- **L-1226. A check that a kernel "has fix X" by finding X's function or log
  text in a module is checked against the match data that decides whether the
  code runs on the target SoC.** #912's 9a relied on
  `omamobile-modem-sleep-policy`, which greps `pcie_gs201_cp.ko` for #232's
  notifier; the text is compiled in for every SoC, but zumapro's `sleep_guard`
  came a day later with kernel #258, so `kernel-2026.11.15` passes the test on
  a 9a with no early refusal registered. *Check:* for a userspace "does the
  kernel have it" test, find the code's gate (`git grep -n '<function>'
  <driver>` and the `if` around its registration), list each SoC's match data
  at each release tag (`git show <tag>:<file> | grep -n '<flag> ='`), and ask
  what the test says on the tag between the two commits. Extends L-1006 and
  L-1129. *From:* #912, round 69, 2026-11-26.
- **L-1225. A "the package checks the running kernel" answer is read for which
  commit the check really proves, when the fix is several commits.** #997's
  regmap `access` probe proves the write-table commit of kernel #262 and not
  the power-off commit that is the actual fix; it holds only because both
  always land together. *Check:* for each proposed probe, name the one commit
  whose presence it shows (`git log -S'<the probed text>'`), list the fix's
  commits, and write in the review when a kernel could have one without the
  other (a cherry-pick, a revert). Extends L-1129 and L-1006. *From:* #997,
  round 69, 2026-11-26.
- **L-1224. A smoke report attached to one PR is read for failures that belong
  to main, and they are named apart from the PR's verdict.** #887's report
  from the 9a showed `omamobile-bt-addr@hci0:11.service` failed, the
  per-connection device that L-469 (round 40) described, and every device
  package on main still carries the same `KERNEL=="hci[0-9]*"` rule. *Check:*
  for each failed unit in a report's "systemd units" row, `git grep -n '<unit
  name>' origin/main -- packages` and ask whether the PR could cause it; if
  not, put it on the maintainer's list with the lesson that already explains
  it. Extends L-469 and L-433. *From:* #887, round 69.
- **L-1223. A smoke report from a boot that skipped the descriptor's overlays
  is evidence for the package, not for the overlays, and the review checks the
  running tree for them.** #914's 11-25 boot passed its required checks while
  the touchscreen node read `disabled` in `/proc/device-tree`, though the
  descriptor names `synaptics-touch-test`; its author noticed only afterwards.
  *Check:* for a report from a device whose descriptor has `DTB_OVERLAYS`, ask
  for one `status` read per overlay node from `/proc/device-tree` (read-only),
  and list the results that depend on each. Extends L-1062 and L-315. *From:*
  #914, round 69.
- **L-1222. A decision posted mid-session is laid against the record's boot
  times for the trials just after it, and a reply written minutes after a
  trial is read for whether it mentions that trial.** #1002's v71 booted 1 h
  40 min after the backup-freshness decision on the old copy, and the author's
  reply twelve minutes later spoke only of "the next session". *Check:* take
  the decision's `created_at`, list every trial row whose boot request is
  later (`grep -n 'requested at\|boot request' <plan>`), and check each row's
  backup column against the rule; read the next reply for each such trial.
  Extends L-1024 and L-1180. *From:* #1002, round 69.
- **L-1221. A contributor's thanks for evidence nobody posted is asked about
  before the change it motivated is reviewed.** #202's author fixed the DSC
  PPS "after that PPS comparison" and asked for "your userspace test"; no
  comment in either repository since the last review held such a comparison,
  so the "60 of 128 bytes" had no source. *Check:* `gh api
  "repos/<r>/issues/comments?since=<last review>"` in both repositories,
  grepped for the noun the thanks names; if absent, ask in the draft where it
  came from and put the answer in the commit message. Extends L-838 and L-61.
  *From:* kernel #202, round 69.
- **L-1180. When a reply lists trials that ran after a "before the next boot"
  request, the trial rows are asked for times, and the source commits' dates
  bound the window.** #1002's notes record v21 to v28 on the phone with no
  dates; v21's source commit is from 17:46Z the day before and the provenance
  commits from 05:05Z, so the boots fall on either side of our 01:11Z request
  and the record can't say which. *Check:* for each trial a reply adds, `gh
  api repos/<fork>/commits/<sha> --jq .commit.author.date` for its source
  commit, lay those beside our comment's `submitted_at` in UTC, and ask for
  the boot times when the window straddles it. Extends L-1024 and L-557.
  *From:* #1002, round 67, 2026-11-24.
- **L-1179. A table assembled from several threads is checked cell by cell
  against the comment each row links, and a figure found only in another
  thread gets that link.** #1029's 9a row carried a night-before mean that is
  in kernel #280's description and not in the #867 comment its Source cell
  names. *Check:* for each row, fetch the linked comment (`gh api
  repos/<r>/issues/comments/<id>`) and grep it for every number in the row;
  for each miss, search the author's other threads (`gh api
  repos/<r>/pulls/<n> --jq .body`) and ask for the second link. Extends L-438
  and L-1023. *From:* #1029, round 67, 2026-11-24.
- **L-1178. A generated overlay that "carries what stock writes" rather than
  the source file's values is checked against the stock driver's types, not
  only its arithmetic.** #1023's nMiscCfg differs from Google's battery file
  because Google's driver ORs `fus << 12` into a `u16`; reading
  `max77779_fg.h` for the field's type is what showed that 0xf870 is the value
  the gauge really gets. *Check:* for each value a generator rewrites "as the
  driver does", fetch the driver function and the struct field it lands in on
  the same branch (`?format=TEXT | base64 -d`), and compute the stored value
  with the field's width. Extends L-985 and L-441. *From:* #1023, round 67,
  2026-11-24.
- **L-1159. A plan finding written the same day as the fix that answers it is
  checked against main's log for that afternoon.** #711's §11.1 says the
  extraction tools sort with the locale's collation; #712 had made all four
  sorts `LC_ALL=C` and merged half an hour after the record was written, so
  the PR's own base already had the fix and the "open" item was closed.
  *Check:* for each open item in a draft's body or plan, `git log -S'<the
  fix's token>' <the record's date>..origin/main -- <the files it names>`, and
  `git grep` the PR's base for it. Extends L-971 and L-936. *From:* #711,
  round 66, 2026-11-23.
- **L-1158. A page over an existing radio feature waits on a run of the
  feature itself on the reference phone, before the page's own run.** #539's
  NetworkManager hotspot path had waited two weeks for its 7 Pro run while two
  other brcmfmac phones showed that the tile's AP mode doesn't start at all
  (#523), and nothing on main records the 7 Pro's AP mode. *Check:* `git grep
  -n -i '<feature>' origin/main -- device/cheetah docs/DEVICES.md` for a
  recorded run of what the page drives; if there is none, the phone test's
  first step is main's own path, with a stop and a decision written for "it
  doesn't start". Extends L-651 and L-574. *From:* #539 with #523, round 66,
  2026-11-23.
- **L-1157. A GPU cell is read against the session's renderer environment, not
  the kernel driver.** #993's row said the PowerVR GPU "works" because
  `pvrsrvkm` binds, while its own `uwsm/env.d` file forced llvmpipe for every
  session. *Check:* `git grep -n
  'LIBGL_ALWAYS_SOFTWARE\|GALLIUM_DRIVER\|QT_QUICK_BACKEND' <head> --
  packages/omamobile-device-<x>` before accepting a GPU "works"; if the
  session falls back to software, the legend's word is "boots". Extends L-28
  and L-1015. *From:* #993, round 66, 2026-11-23.
- **L-1156. A draft titled "stage 0" is read by its commit subjects before its
  title, because a day of flashes can arrive as notes commits.** #1002 opened
  as read-only stock facts on a locked phone; 33 commits the next day recorded
  an unlock and about thirteen slot B flashes and boots, while the title,
  description and Wanted row stayed "stock facts". *Check:* `git log
  --format='%cI %s' origin/main..<head> | grep -i -E
  'flash|stag|boot|hardware|trial|unlock|verify'`; any hit turns a docs draft
  into a bring-up record, read against L-109 and CONTRIBUTING §3.2 and §3.3.
  Extends L-486 and L-922. *From:* #1002, round 66, 2026-11-23.
- **L-1155. A notes table of slot bytes is read across every boot it skips,
  not only the rows it shows.** #1011's two diagnostic rows were consistent
  with Fastboot, but the bytes just before the write (0x35 `04`, from `0c`)
  and the retry count Fastboot read afterwards could only come from an
  unrecorded step between them. *Check:* lay each recorded byte from every
  read (rows, preflight copies, "differed only at") in boot order, apply what
  each boot and Fastboot visit should change, and ask for every step a jump
  needs. Extends L-884 and L-1082. *From:* #1011, round 66, 2026-11-23.
- **L-1154. A record of "an image built from this branch" is read for its
  "plus" clauses before it counts as a boot of the branch.** #931's RAM boot
  carried the owner's local disk-encryption unlock in the init, needed because
  that phone's root is LUKS2, so the shared init that ran was not the PR's,
  and the merged descriptor can't boot that phone. *Check:* `grep -n -i
  'plus\|not part of\|local\|on top' <the record>` around each boot a PR
  cites, and name which shared files ran as written. Extends L-802, L-436 and
  L-361. *From:* #931, round 66, 2026-11-23.
- **L-1119. A notes entry that explains how two packages got onto a phone is
  read through the newer package's `depends=`.** #970 answered "which of the
  two came from where" exactly, and the locally installed device package's
  versioned dependency on `omamobile-audio` shows a third package had to move
  with it, from the phone's channel. *Check:* `git show
  <commit>:packages/<p>/PKGBUILD | grep depends` for the locally installed
  package, compare each versioned entry with the date of the image the entry
  names, and ask for `pacman -Q` of whatever must have come along. Extends
  L-1075 and L-358. *From:* #970, round 65, 2026-11-21.
- **L-1118. When a contributor's reply says "fixed, and here is a short run",
  the run's stop point is compared with the lines the fix changed.** #953's
  run of the new head ended before its second part, while the commit rewrote
  that part's sampling line; the description still offered the first commit's
  full run as the evidence. *Check:* for each on-phone run named in a reply,
  list which numbered steps of the tool it reached, and `git diff <old head>
  <new head>` for hunks in the steps it didn't; ask for the run that reaches
  them. Extends L-936 and L-109. *From:* #953, round 65, 2026-11-21.
- **L-1107. A hardware request written as a list is answered clause by clause
  from each record, with "seen" kept apart from "read back".** Kernel #218's
  description shows the panel lit once on an unidentified tree, and on the
  exact merge shows state values for brightness and blanking that nobody
  watched; laid in a table against the five things asked, the gap is two
  observations, not "a test". *Check:* split our own request at its commas,
  give each record a column, and mark each cell seen, read back or absent;
  then ask only for the absent cells, and say which later PR could carry them.
  Extends L-811, L-380 and L-724. *From:* kernel #218, round 64, 2026-11-21.
- **L-1106. Two reports "from the same running session" are compared field by
  field before the claim "no boot in between" is carried forward.** #714's two
  `phone-smoke` reports, two and a half hours apart, went from six `dmesg`
  error lines to none, and a third comment named the session differently; each
  said no boot was started. *Check:* diff the two reports' kernel-health,
  package and thermal rows; where a boot-time line disappears, ask for
  `/proc/sys/kernel/random/boot_id` and uptime with every later report from a
  phone under a hold, and ask that `tools/phone-smoke` print both in its
  header. Extends L-1086, L-1011 and L-557. *From:* #714, round 64,
  2026-11-21.
- **L-1105. A `g<hash>` in a contributor's kernel release that is on no branch
  can be GitHub's own test merge of an open PR.** #500's and kernel #218's
  records name one such hash; `gh api repos/<r>/commits/<hash>` answers "Merge
  <PR head> into <base>", which says the tested tree was exactly the published
  base plus that PR, and the file's blob id can be read from the same ref.
  *Check:* before calling a release's hash unpublished, ask the API for the
  commit in the upstream repository as well as the fork, and read its two
  parents. Extends L-202 and L-65. *From:* #500 with kernel #218, round 64,
  2026-11-21.
- **L-1090. A claim about a third-party type's behaviour across suspend is
  settled by reading its source at the packaged commit, timer by timer.** #924
  said Quickshell's `SystemClock` shows the old time for up to a minute after
  a wake; `clock.cpp` at the packaged commit has one `QTimer` armed for the
  time to the next tick and no re-read on resume, and `setEnabled(true)` reads
  the time at once, which is both the bug and the fix. *Check:* fetch the file
  at the commit in `pacman -Q`'s version, find every `timer.start` and what
  recomputes the time, and confirm the property the fix toggles exists there
  before accepting a stub that declares it. Extends L-737 and C-30. *From:*
  #924, round 63, 2026-11-20.
- **L-1086. A "did you reboot or restart?" answer is checked against a log
  line only the new code prints.** On #626 the contributor proved the copied
  files were loaded at boot, not by a restart of the modem stack, with one
  sitd PID for the whole boot and a log line that exists only in the branch.
  *Check:* when asking how hand-copied code came to run, ask for the daemon's
  PID and start time for that boot and one line the new code alone prints;
  then `git grep -n '<the line>' origin/main <head>`. Extends L-183 and L-564.
  *From:* #626, round 63, 2026-11-20.
- **L-1084. An offer to test a "clear a stray bit" fix on a phone whose bit is
  clear is weighed against what that boot can show.** On kernel #261 an 8 Pro
  owner offered a boot check; with a cached regmap the write is skipped when
  the bit is clear, the phone's package doesn't enable the path, and its
  charger limits are undecided, so the run would add risk and prove a log
  line. *Check:* before accepting a second phone's run of a conditional fix,
  name the condition on that phone (the register read), whether its package
  enables the path, and what open decision the run would step into; ask
  instead for the read from the triggering state. Extends L-612 and L-440.
  *From:* kernel #261, round 63, 2026-11-20.
- **L-1075. A notes entry's package list is checked against each version's
  merge date, even in a docs-only PR.** #928's entry pairs a shell from 11-09
  with a device package merged on the day of the test and calls the set
  "published packages"; the dates show they can't have come from one update.
  *Check:* `git log -S'<version>' origin/main -- packages/<p>/version` for
  each version an entry names, and compare the dates with the entry's own date
  and the nightly publish. Extends L-358 and L-436. *From:* #928, round 63,
  2026-11-20.
- **L-1074. A matrix cell a contributor rewrites in their own words is run
  through the site's `parseCell` regex, not only read.** #871's reworded cell
  (`WIP ([link](...)). Sentences ... [link](...).`) reads fine on GitHub, but
  the parser's bracket group is greedy to the cell's last `)`, so the final
  link lost its closing bracket; round 60 had checked only the form we
  suggested. *Check:* cut the changed cell out with `awk -F'|'`, run
  `devices.ts`'s regex on it in `node`, and read the detail string for a link
  without its `)`; a cell with text after the bracket must not end in a link.
  Extends L-197 and L-66. *From:* #871, round 63, 2026-11-20.
- **L-1051. A "later images have the fix" sentence written while a PR waits is
  checked against the releases cut since.** #633's plan line said images after
  2026.11.08 mask the unit; two releases shipped without it while the PR was
  open. *Check:* `git tag -l 'release-*'` and `ls docs/release-notes` against
  every release name a diff uses as a boundary. Extends L-774 and L-653.
  *From:* #633, round 63, 2026-11-20. (Extended 2026-11-25: the mirror case,
  kernel tags. #1028 wrote "not in any release tag yet" for its minimum kernel
  on 11-24, and `kernel-2026.11.24`, tagged that evening, carries half of it
  (#289). Run `git -C <kernel> tag --contains <commit> 'kernel-*'` for each PR
  a minimum-kernel line names, at every round the PR stays open. Extends
  L-774. *From:* #1028, round 68.)

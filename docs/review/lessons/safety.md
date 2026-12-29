<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Safety model (AGENTS.md section 1) (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1375. Unchanged checksums of the NV partitions say nothing about what a
  modem command made the modem store.** *Why:* Linux never writes those
  partitions; the modem works on RAM copies, so the checksums stay equal
  whatever it writes. *Check:* for a claim that a request "leaves the NV
  alone", ask for `omamobile-modem nv-overlay diff` before and after, with the
  overlay on. *From:* #1207, round 98, 2026-12-24.
- **L-1374. A single-slot port's "backup from a temporary recovery" is itself
  the first flash.** *Why:* without fastboot there is no RAM boot, so the
  recovery is written before the backup that must come first. *Check:* in the
  plan, name the command that starts the backup environment and the partition
  it writes, and compare it with CONTRIBUTING 3.1's order. *From:* #1563, round
  98, 2026-12-24.
- **L-1373. A versioned dependency on a number another open pull request also
  claims is a safety finding, not only a numbering one.** *Why:* #1145's
  `omamobile-usb` needs the lock that sets the hint through
  `'omamobile-omarchy>=0.1.67'`; #1572 claims the same number without that
  patch, the two merge without a conflict, and the dependency would then let
  USB data through on a locked phone. *Check:* for each `>=X` a pull request
  adds for a feature it ships itself, look for X on the other open heads, and
  list every line that must move with the number. Extends L-426 and L-477.
  *From:* #1145 with #1572, round 98, 2026-12-24.
- **L-1365. A reply that says "no new hardware trial" is checked against the
  trial records in the commits pushed after it.** *Why:* slot tries are
  counted, and a stated pause can be overtaken by a later push. *Check:*
  compare the reply's time with the commit times, then grep the added lines for
  new "Attended" headings. *From:* #1002, round 97, 2026-12-23.
- **L-1364. An owner's "this kernel has fix X" file names the kernel release.**
  *Why:* #1537's empty marker would have passed every later kernel, fixed or
  not, and the guarded step hangs the phone. *Check:* for a marker about the
  kernel, ask what it says after `omarchy update`, and test it with another
  release. Extends L-1129 and L-1226. *From:* #1537, round 97, 2026-12-23.
- **L-1346. A package rename that moves a phone's own state is reviewed as a
  migration: what is consent, what is in use, and when it moves.** *Why:* the
  proposed rename of `omamobile-device-hotdog` moves an RPMB opt-in file, the
  owner's vendor files and enrolled fingers; an install script would do it
  under a running service that may not restart in the same boot. *Check:* list
  every path outside the package that carries the old name (`git grep -n
  '/etc/omamobile/\|/var/lib/' <package>`), mark each as consent, state or
  cache, and ask for "rename only if present", a move before the service
  starts, and an answer for both folders existing. Extends L-442. *From:* #1316
  with #931, round 96, 2026-12-23.
- **L-1345. A patch that publishes a component's state at start is read against
  that component's crash recovery.** #1145's lock patch sent "unlocked" to
  logind whenever the shell started, while the compositor could still hold the
  previous shell's lock and the recovery check ran in the background; four
  rounds missed it. *Why:* a freshly started process has empty state, and empty
  reads as "unlocked". *Check:* for each state a patch sends at start
  (`Component.onCompleted`, a unit's start), grep the same file for `stranded`,
  `recover` and `restore`, and ask what the reader sees between the start and
  the recovery's answer; the signal should wait for that answer or keep its
  last value. Extends L-1250. *From:* #1145, round 96, 2026-12-23.
- **L-1344. modprobe runs the first matching `install` line, so a check that
  accepts any `/bin/false` line can pass on a config that loads the module.**
  *Check:* put a loading line in `a.conf` and `/bin/false` in `b.conf`, and
  compare the tool's answer with `modprobe -n -v -b -C <dir>`. *From:* #1554,
  round 96, 2026-12-23.
- **L-1343. A check that guards the next boot reads only configuration that
  survives the reset.** *Why:* #1554 moved a check from files to `modprobe -c`,
  as we had asked (L-1260, since corrected), and so began to accept a blacklist
  in `/run/modprobe.d`, which the reset it protects against deletes. *Check:*
  for a "blocked at the next boot" check, list the tool's search path
  (`strings` on the library, the man page) and its other inputs
  (`/proc/cmdline`), put the setting only in each volatile one, and expect a
  refusal; for modprobe pass `-C` with the persistent folders. Extends L-1260.
  *From:* #1554, round 96, 2026-12-23.
- **L-1312. A change to the shared storage guard is run against every device
  descriptor's own `UFS_RW` and LUN layout, not only the new phone's.** Two
  phones list `boot_b` in `UFS_RW` although it is on a LUN the guard never
  opens. Main ignores that; a guard that waits for every listed name closes
  everything. *Check:* build a fake `/sys/class/block` per descriptor, run
  main's and the head's guard, and compare which partitions stay writable.
  *From:* #1536, round 95, 2026-12-22.
- **L-1311. An "interrupts count" check in a runbook is placed after the step
  that enables the interrupt.** *Why:* `qcom-qbt.c` requests its lines with
  `IRQF_NO_AUTOEN` and enables them on an ioctl, so a check before the service
  starts can only read zero. *Check:* `grep -n 'NO_AUTOEN\|enable_irq'` in the
  driver and name the caller. *From:* #1535 with kernel #456, round 95,
  2026-12-22.
- **L-1310. A runbook copied from a sibling phone is walked through the
  runner's branch for this phone, naming who creates each file an irreversible
  step reads.** *Why:* #1535's first-start steps reused the 9a's `install
  persist-ss/0 tdp.img`, but there the file came from an earlier hand-made
  copy, and the runner's own copy is made only on phones without mapped stores;
  the runner checked only that the result exists. *Check:* for each file a
  runbook step reads, `grep -n '<name>'` the runner for the line that writes it
  and read the condition around that line (`MAP_STORES`, the device `case`);
  then read what the guard checks beyond existence. *From:* #1535, round 95,
  2026-12-22.
- **L-1287. A single-slot entry whose `boot` holds a second-stage bootloader
  names which fastboot writes it.** *Why:* #1524's row says "written whole from
  its start", while its description updates through lk2nd's fastboot, whose
  `boot` is a virtual partition starting 512 KiB in. The combined image would
  land after lk2nd. The accepted jeter row (#1503) has the same gap. *Check:*
  for any port with lk2nd or another chainloader in `boot`, read how that
  loader names and offsets the partition (`lk2nd/device/2nd/partition.c`), then
  compare every `flash boot` in the entry and the plan with the fastboot it is
  typed into. Extends L-856 and L-1092. *From:* #1524, round 94, 2026-12-21.
- **L-1286. A feature's default is read against its own runbook's limits.**
  #1516 put `wireless-charging` in the default overlays while its W5 said "no
  longer sleep until FOD is in", a limit no owner would know. *Check:* for each
  overlay, unit or package a PR turns on by default, grep its plan for `until`,
  `no longer than`, `attended` and `not run`, and ask whether an owner's
  ordinary use crosses the limit. Extends L-1060 and L-861. *From:* #1516 with
  kernel #442, round 94, 2026-12-21.
- **L-1285. When a decision forbids a step that a runbook already contains, the
  runbook step is re-read, not only the rule's own paragraph.** #1316 added
  "nothing flashes boot_a" to its status section while H4 still instructed that
  flash. *Check:* grep the plan for the forbidden command after the rule is
  added, and ask that each hit be marked as history. *From:* #1316, round 94,
  2026-12-21.
- **L-1284. "Opt-in" in a fingerprint pull request is checked against the
  package's wants link and the runner's consent list.** *Why:* #1535 said
  opt-in while the package enables the unit. *Check:* `grep -n 'wants/'
  packages/omamobile-fingerprint/install`, the unit's `Condition` lines, and
  `AUTO_START` in the runner. *From:* #1535, round 94, 2026-12-21.
- **L-1283. A `-` added to an `ExecStartPre=` in a shared unit is read for what
  the failure used to prevent.** *Why:* #1535 made `modprobe goodix_fp`
  optional for one phone, and on every phone that line had also been the stop
  before storageproxyd's RPMB writes. *Check:* `git diff <base>...<head> --
  '*.service' | grep '^+Exec.*=-'`, then follow the start path to the first
  irreversible step with that command failing. *From:* #1535, round 94,
  2026-12-21.
- **L-1248. A GPT writer's "one copy stays valid" property is checked against
  the target's own headers, because a disk can point both headers at one entry
  array.** On a second Pixel 3a both headers point their entries at LBA 2, so
  `SLOT_B_MARK`'s primary and backup entry sectors are the same, every mark
  passes through a moment with no valid table, and the tool's "copies equal"
  check passes trivially. *Check:* for a new or reported `SLOT_B_MARK`,
  compare `P_ENT` with `B_ENT` and ask for each header's `PartitionEntryLBA`
  (bytes 72-79) as read; equal values mean the write order changes (one
  header, the entries, the other header), or the §3.1 entry names the window
  and the owner accepts the EDL case explicitly. Extends L-727 and L-698.
  *From:* #1070, round 73, 2026-11-29.
- **L-1247. A third party's bring-up report on a device PR is read for
  protected writes before its results, and a fix it proposes is checked for
  the phone family it was written for.** A report on #1070 recorded a GPT slot
  mark made by hand with a locally changed `tools/mark-slot-b`, on a phone
  with no CONTRIBUTING §3.1 entry, planned to repeat it after every kernel
  flash, and proposed extending `omamobile-boot-success` (a Tensor `devinfo`
  writer) to eMMC; the PR's author endorsed the last. *Check:* `grep -n -i
  'mark\|slot_successful\|fastboot .*flash\|devinfo\|boot-success\|by hand'
  <the comment>`; for each hit name the rule (AGENTS.md §1's GPT line,
  CONTRIBUTING §3.1), and for a proposed tool change, `git grep -l '<tool>'
  origin/main -- 'packages/omamobile-device-*'` for which devices ship it.
  Extends L-359, L-1193 and L-486. *From:* #1070, round 72, 2026-11-29.
- **L-1246. A fixture that hands PID 1 to stock Android init is read for every
  init script that init can parse, not only the services its own rc starts,
  and the record is asked for the boot's evidence of what started.** #1002's
  RAM boot replaces `init.rc`, and its packer refuses any other `.rc` under
  the auto-import directories, which is what keeps storageproxyd (an RPMB
  writer) out; the record's sections said what the design keeps out, not what
  the log showed. *Check:* `grep -n 'service \|import\|AUTO_IMPORT\|glob('
  <the packer and rc>` for every place another script could be read, then ask
  for one ramoops or last-kmsg line per trial that lists the started services.
  Extends L-1012, L-1185 and L-158. *From:* #1002, round 72, 2026-11-29.
- **L-1245. A hang marker around a start that the kernel also makes on its own
  is read for which boots it guards.** #1138's marker sits around the firmware
  script's `echo start` for the remote processors, but the script returns at
  "already installed" before it reads the marker, and from the second boot on
  `qcom_q6v5_pas` boots the DSPs itself at module load, so a hang on any later
  boot leaves a marker that nothing reads. *Check:* for a marker in a boot
  unit, list every path to the guarded action (the script's own start, the
  driver's probe or auto-boot, udev) and find the `[[ -e $marker ]]` line on
  each; for a remoteproc, read the driver's `auto_boot` and whether the module
  is blacklisted. Extends L-1108 and L-170. *From:* #1138, round 72,
  2026-11-29.
- **L-1244. A superblock-only difference in a protected partition's compare is
  dated with the phone's own journal, in the clock the superblock was written
  with, before anyone guesses which boot made it.** #931's `persist` showed
  one more mount and new mount and write times since its reference set, and
  the record called it "most likely one of our boots" from the 1970 date: a
  raw RTC clock, which a stock Qualcomm boot also starts with. *Check:*
  `debugfs -c -R stats <node>` for the last mount time, `journalctl
  --list-boots` for the boot that covers it, then `journalctl -b <id> -k -g
  'EXT4-fs'`; no covering boot means a boot that didn't write this root's
  journal (stock, a RAM boot, the initramfs). Report it to the maintainer as a
  CONTRIBUTING §3.1 event, and keep the old reference until the cause is
  named. Extends L-168 and L-1043. *From:* #931, round 72, 2026-11-29.
- **L-1243. A stock-restore runbook's recovery step is read against what that
  screen offers and what stock may do before any screen, with the reference
  phone's and the 9a's records beside it.** #1070's A5 told the owner to pick
  "Reboot to bootloader" on "Cannot load Android system", a prompt that offers
  only "Try again" and "Factory data reset" on the 7 Pro (AGENTS.md, boot
  chain), and called the step low risk with the Arch root on `userdata`, while
  the 9a's stock overwrote `userdata` with no prompt at all. *Check:* for each
  "stock is expected to stop in recovery" in a runbook, `grep -n -i
  'recovery\|Try again\|Factory data reset\|overwrote userdata' AGENTS.md
  device/*/NOTES.md`, name the button path the records show works (Volume Down
  + Power), and ask that the step's Risk name `userdata` when stock reaches
  it. Extends L-260, L-158 and L-205. *From:* #1070, round 71, 2026-11-28.
- **L-1242. A file-sharing daemon is read for whether it follows symlinks, and
  its unit for what else in the home it can open.** #1145's umtprd lists with
  `stat64`, so a link in a shared folder reaches `~/.ssh`, while the package's
  text promised "never the home". *Check:* `grep -n
  'lstat\|stat(\|stat64\|O_NOFOLLOW\|realpath' <daemon source>` in the pinned
  tarball, and the unit's `ProtectHome=` and `BindPaths=`; ask for the shared
  folders to be bound into an otherwise empty home. Extends L-1186 and L-571.
  *From:* #1145, round 71, 2026-11-28.
- **L-1241. A sensor daemon that gains an actuator in a later commit of the
  same PR is re-read as an actuator, its default included.** #931's
  `omamobile-hotdog-sar` arrived as "nothing is sent to the modem", and two
  commits later it sent the modem a SAR state and Wi-Fi a power limit from a
  unit started at boot. *Check:* for a new daemon in a device PR, `git log -p
  <first reviewed head>..<head> -- <the daemon>` for added `sendto`,
  `subprocess.run`, `iw `, `qmicli` and QMI service ids; list each with its
  default and the unit's wants link, and put any radio change that is on by
  default to the maintainer (L-137, L-1125). *From:* #931, round 71,
  2026-11-28.
- **L-1200. A "microphone off" switch built on device-node permissions is
  checked against the root daemons that open the same PCM.** #1066 locks every
  capture PCM away from the session, while the 7 Pro's phone service, running
  as root, opens the AoC capture PCM itself for every call, so a call with the
  switch "off" still carries the microphone. *Check:* `git grep -n
  'snd_pcm_open\|hw:{\|arecord\|CapturePCM' origin/main -- packages` outside
  the session's own audio, and for each hit read the unit's `User=`; a root
  holder is either made to honour the switch or named in the switch's text.
  Extends L-1128 and L-608. *From:* #1066, round 69, 2026-11-26.
- **L-1199. A privacy fix that keeps the old source as a fallback is read for
  when the fallback runs and what it gives with no input.** #1073's Bluetooth
  address used `systemd-id128` as asked, but fell back to `sha256` of the
  serial, and of the empty string when there is none, which gives every such
  device one address. *Check:* for each `|| fallback` around an identifier,
  run the fallback with its input absent and print the result. Extends L-563.
  *From:* #1073, round 69.
- **L-1198. A fetch tool's docstring that says "verifying" is read against the
  code before a PR adds a security component through it.**
  `tools/alpine-fetch.py` says "verifying checksums" and compares sizes only,
  with the index's signature unread; #1103 would bring cryptsetup, the program
  the disk PIN goes into, through it. *Check:* for every new package a PR adds
  to an existing fetch, `grep -n 'sha\|sign\|verify\|gpg\|SIGN' <fetcher>` and
  say what the downloaded bytes are compared with (a pinned hash, a signed
  index, a size, nothing). Extends L-632 and L-895. *From:* #1103, round 69.
- **L-1197. A marker that a later change will read as "the owner proved who
  they are" lands with its reader, not before.** #1103's init writes
  `/run/omamobile/disk-unlocked` for a lock skip that is still decision PD3.
  *Check:* `git grep` each new `/run` or `/var/lib` marker in the head for its
  readers; a security marker with none is asked out until the reader comes.
  Extends L-1017. *From:* #1103, round 69.
- **L-1196. Before mutating away a refusal that stands in front of phone I/O,
  read which phone tools the test puts first on `PATH`, and run the mutation
  under `timeout -s KILL`.** Removing `cmd_fastboot`'s `qcom-abl-v2` refusal
  sent #1102's test into `fastboot`'s `adb get-state` loop;
  `tests/boot-method` stubs `adb`, `fastboot`, `ssh` and `docker` in `$t/bin`,
  so nothing reached the Pixel 7 Pro on the review machine's cable, but only
  because of the stubs, and the run hung rather than failed. *Check:* `grep -n
  'for cmd in .*adb\|PATH=' <test>` before the mutation; if a phone tool is
  not stubbed, don't run it. Extends L-963 and L-1029. *From:* #1102, round
  69.
- **L-1195. A device PR that carries a writer the maintainer has put on hold
  is asked what merges of it, not only what runs.** #931's hold covers running
  `slot-a-mark write` and `restore`; the merge itself would ship the GPT
  writer to main with no §3.1 entry. *Check:* for each hold on a write, `git
  grep -n '<the tool>' <head>` and ask whether the writing verbs are in what
  merges; prefer the read-only verbs now and the writer with its entry.
  Extends L-224 and L-284. *From:* #931, round 69.
- **L-1194. A kexec flow that sets `androidboot.slot_suffix` by hand opens the
  storage guard's slot B allowlist without slot B having booted.** #1099's
  boot 3 did so to `dd` slot B's images from a kexec'd initramfs. *Check:*
  grep a bring-up record for `slot_suffix=` on a hand-written command line,
  and name the writer it enabled; a flow the tools can't serve is a tool
  request, not a precedent. Extends L-82 and L-89. *From:* #1099, round 69,
  2026-11-26.
- **L-1193. A device PR's "before step 2" prep is read for a write to a
  partition our rules forbid, however it is worded.** #1099 recorded `fastboot
  --slot=b flash bootloader` as the step that made the slots' bootloaders
  match, "with the owner's yes", in the results of a first light; CONTRIBUTING
  §3.1 forbids exactly that fix and gives the OTA-twice path. *Check:* `grep
  -n -i 'fastboot .*flash\|--slot\|flash bootloader\|flash radio\|flashing'
  device/<x>/*.md` on every new device PR, and for each target that isn't slot
  B's boot images or `userdata` through the installer, report it apart from
  the verdict as a §3.1 event. Extends L-359 and L-2. *From:* #1099, round 69,
  2026-11-26.
- **L-1192. A device package's storage rule is diffed against the reference
  phone's for mode, not only for presence.** #1073 had a
  `10-omamobile-storage.rules` (L-1120's file check passes) whose
  `MODE="0440"` left the whole eMMC readable by group `disk`, where cheetah's
  whole-disk rule is `0000`, and whose `SUBSYSTEM=="block"` can't reach the
  eMMC's RPMB node (`mmc_rpmb`). *Check:* `diff` the new rule with
  `packages/omamobile-device-cheetah/vendor/udev/rules.d/10-omamobile-storage.rules`,
  read each `MODE=` and `UDISKS_IGNORE`, and list the device's protected nodes
  that are not block devices. Extends L-1120. *From:* #1073, round 69.
- **L-1191. A new device's storage-guard work is searched for a twin across
  every open device and guard PR, not only the device's own, because each new
  SoC family brings its own copy and a split-out fix can restate an older
  one.** #1072 (eMMC for a MediaTek tablet) and #1070 (eMMC for the Pixel 3a)
  arrived two hours apart and rewrite the same three functions differently;
  #1074 restates #919's fix with one difference (the node), a week after #919
  was reviewed as ready, and neither mentions the other. *Check:* `gh pr list
  --state open --json number,files` filtered to `initramfs/init` (and
  `--search "initramfs in:title"` for the older ones), `git diff
  origin/main...<head> -- initramfs/init | grep '^+.*mmcblk\|^+.*nvme'` on
  each, then the L-1030 base-versus-head run for each twin on the same fake;
  name the twin in both reviews and say which cells differ. Extends L-923,
  L-720 and L-1031. *From:* #1072 with #1070, and #1074 with #919, round 69.
- **L-1190. A storage-guard extension for a new bus is probed with the device
  at the index the code doesn't name.** #1072 guarded `mmcblk0` by name;
  mainline takes the number from the DT `mmc` alias or probe order, so an eMMC
  at `mmcblk1` (no alias, or a microSD host first) was entirely writable and
  the hand-over check reported nothing, while the suite passed. *Check:* for
  any new disk family in `ufs_ro_pass`, run the head's guard on a fake with
  the internal device at index 1 and a removable one at 0, plus every
  sub-device the driver creates (`boot0/1`, `gp0-3`, `rpmb`); the internal
  device must end read-only or allowlisted, and `ufs_unguarded` must name
  anything left writable. Extends L-1030 and L-321. *From:* #1072, round 69.
- **L-1188. A plan that ends every trial with a stock boot makes its backup
  older than the next trial by construction.** #1002's backup was taken in a
  rescue; v40 and v41 each followed a return to stock on slot A, and a stock
  boot rewrites `efs`, `persist` and `modem_userdata`. *Check:* for a bring-up
  plan whose return step boots stock, list each trial with the stock boot
  before it, and ask which backup or `tools/nv-backup --check` covers the
  PMIC, CPM or radio work in it. Extends L-168 and L-1061. *From:* #1002,
  round 68, 2026-11-25.
- **L-1187. A device draft's commits are checked for shared paths every round,
  because a bring-up branch can pick up a guard change on the way.** #1002's
  round-68 head gained `initramfs/init` and `tools/nv-backup` commits under
  device-sounding subjects, while the phone ran neither (its rescue used a
  stock kernel and a device ramdisk). *Check:* `git diff --stat
  origin/main...<head> -- bin tools initramfs rootfs tests packages AGENTS.md
  CONTRIBUTING.md` at the start of each round, and for each hit ask whether
  the record's boots ran that file. Extends L-1121 and L-1156. *From:* #1002,
  round 68, 2026-11-25.
- **L-1186. A bind mount added to a vendor chroot is judged by what every
  process in the chroot can then open, not only by what our helper needs.**
  #1055 bound the host's whole `/dev/input` read-only so the bridge could find
  a rebound touchscreen; read-only still lets Google's HAL and storage proxy
  read every key and keyboard. *Check:* `git diff origin/main...<head> --
  'packages/*/lib/*chroot*' | grep '^+.*bind '`, list for each new bind the
  device nodes it exposes and the processes the runner starts in that root,
  and offer the narrowest node the helper needs, bound by the host-side
  runner. Extends L-571 and L-1126. *From:* #1055, round 68, 2026-11-25.
- **L-1185. A package step that turns on an upstream unit "as upstream's first
  run does" is read for the safety condition in that unit's own comment, and
  the condition is checked on a phone.** #1054 enables Omarchy's
  `bt-agent.service`, whose comment calls auto-accepting pairings safe because
  the adapter is pairable only while Omarchy's panel scans; the PR's own
  reading on a 9a was `Pairable: yes`. *Check:* `bsdtar -xOf` the signed
  package's unit, list each "safe because" clause, and ask for the read-only
  state that tests it (here `bluetoothctl show | grep -E
  'Pairable|Discoverable'`, never the full output, which holds the address) on
  the reference phone. Extends L-1166 and L-1126. *From:* #1054, round 68,
  2026-11-25.
- **L-1162. A driver that starts writing a PMIC function's shadow registers is
  checked against the vendor's load for any command that commits them to
  non-volatile memory, and the write table is compared with the vendor's list
  register by register.** Kernel #294 turned the 9a's read-only gauge driver
  into a model loader at the chip's second address; reading Google's
  `max77779_update_custom_parameters()` beside the PR's `max77779_nvm_reg()`
  showed the same 21 shadow registers, at the addresses Google's
  `max77779_v20240115_regs.h` gives, and no NV-copy command, which is what
  makes "writes only shadow registers" true rather than assumed. *Check:*
  `grep -n 'COMMAND\|CMD\|COPY\|0xe904\|_nv' <vendor file>` and list every
  register the vendor writes at the second address against the PR's
  `writeable_reg`; any extra register or a commit command goes to the
  maintainer as a write to non-volatile memory. Extends L-2, L-163 and L-542.
  *From:* kernel #294, round 67, 2026-11-24.
- **L-1161. A new early branch in `cmd_flash` or `cmd_push` is listed against
  every check the normal path runs before its first write.** #1002's
  `--stage-only` returns before `load_device`, so `BOOT_METHOD`'s refusals,
  `check_avb_image_sizes`, `in_fastboot` and `slot_b_allowed` don't run, with
  a device script's own checks in their place. *Check:* `awk '/^cmd_flash\(\)
  \{/,/^}/' bin/omamobile`, list each `die` or check above the first `fastboot
  … flash`, and mark which ones the new branch reaches; a branch that sources
  a file under `device/` is a device path in a shared tool. Extends L-1029 and
  L-1121. *From:* #1002, round 67, 2026-11-24.
- **L-1160. A generated list of people in a shipped app is read for the
  guesses that made it, not only for emails.** #1030's credits generator kept
  emails out and printed its guesses, but one of them links a commit name to a
  GitHub login by matching letters alone, and the result goes to every phone.
  *Check:* for a PR that adds contributor names to a package, read the
  generator for every rule that joins two identities, name the data behind
  each (GitHub's email-to-login mapping is data, a spelling match is not), and
  put "ship it, and how" to the maintainer under the privacy rule. Extends
  L-563 and L-324. *From:* #1030, round 67, 2026-11-24.
- **L-1126. A polkit rule copied from an accepted one is judged by what its
  action does when a process outside the page starts it, not by the
  precedent.** #1009's firewall rule has the shape of main's charge-limit
  rule, but where that one moves a battery threshold, this one turns the
  phone's inbound filter off, silently and across reboots, for any process in
  the session; the page's confirm dialog doesn't count, since the rule
  bypasses it. *Check:* for each new `polkit.Result.YES`, write down what the
  unit does with each allowed instance, whether it lowers a security default,
  whether it persists, and whether anything tells the user. Extends L-171 and
  L-285. *From:* #1009 and #1015, round 66, 2026-11-23.
- **L-1125. A device PR that fills an empty `DTB_OVERLAYS` is read overlay by
  overlay for which ones its title names.** #1005's title is "the AoC's sound
  and sensors", and three of its six overlays (fingerprint, Trusty, torch),
  plus a package in `ROOTFS_PACKAGES`, turn other subsystems on by default,
  one of them an RPMB writer at first start. *Check:* `git diff origin/main
  <head> -- device/<x>/device.conf | grep
  '^+.*\(DTB_OVERLAYS\|ROOTFS_PACKAGES\)'`, list each added name with the
  subsystem it enables and whether the title or a commit subject names it;
  anything unnamed goes to the maintainer as its own default-on decision.
  Extends L-1060, L-137 and L-340. *From:* #1005, round 66, 2026-11-23.
- **L-1124. A plan's "first UFS probe" is read for the one write mainline's
  UFS core makes to the device on its own: `bRefClkFreq`.**
  `ufshcd_set_dev_ref_clk()` (`drivers/ufs/core/ufshcd.c`, before the gear-up)
  reads the attribute and writes it when it differs from the rate of the
  host's `ref_clk` clock in the device tree; the storage guard can't stop a
  query UPIU, and #1002's next step was a first probe with a newly described
  host. *Check:* for a new board's UFS node, name its `ref_clk` rate, compare
  it with stock's (the live DT or the stock driver's log), and put that
  comparison in the runbook's Expect before the first probe. Extends L-1077
  and CONTRIBUTING §3.2. *From:* #1002, round 66, 2026-11-23.
- **L-1123. A record that boots another device's release root image on a new
  phone is checked for what that image's device package does once storage
  appears.** #1002 ran the 7 Pro's 2026.11.15 root as PID 1 on a Pixel 11 Pro
  with no disks; with UFS up, `omamobile-device-cheetah`'s boot-success unit
  would make another phone's `devinfo` and its LUN writable, and write it if
  the layout read 3.15. *Check:* for any "reference root" in a new port's
  notes, list the reference device package's boot-started units (`git ls-tree
  -r origin/main packages/omamobile-device-<ref>/vendor/systemd/system | grep
  wants`) and say which of them write storage. Extends L-567 and L-285.
  *From:* #1002, round 66, 2026-11-23.

<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Shared code and the reference device (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1386. "Started by hand" in a device README names the unit, not the script
  behind it, when another unit has `Requisite=` or `Requires=` on it.** *Why:*
  run as a script, the service stays inactive and the dependent unit refuses.
  *Check:* grep the README for the script's name and the package's drop-ins for
  `Requisite=`. *From:* #1548, round 98, 2026-12-24.
- **L-1385. A change to a shared policy script is compared by running main's
  copy and the head's over a table of the other phones' states.** *Why:* the
  PR's own tests change along with the script, so they can't show that the
  other phones are unaffected; 36 cases for three phones took seconds on #1548.
  *Check:* extract both versions with `git show`, set every input through the
  script's own variables, and compare the output and exit code for each phone's
  compatible string. Extends L-1030. *From:* #1548, round 98, 2026-12-24.
- **L-1384. A second window that can be closed from outside is walked with a
  call up and the first window closed.** *Why:* omaphone #8's close action
  could end the app during a call. *Check:* for each `remove_window` or `quit`,
  list the windows left and whether a call is live, and ask for a test of that
  state. *From:* omaphone #8, round 98, 2026-12-24.
- **L-1383. An app that keeps a radio or a poll running "while it is in front"
  is run against the service that stops the same thing on purpose.** *Why:*
  omanfc restarted NFC polling after each stop by the screen-off rule, and then
  took the loop for its own; its tests had only the app talking to neard.
  *Check:* with the PR's stand-in, turn the shared state off from a second
  connection while the app is active, and read the call log and the state after
  the app leaves. Extends L-235. *From:* #1569, round 98, 2026-12-24.
- **L-1382. An asynchronous "record, then send" is walked with the target
  changed between the start and the end.** *Why:* omamessages #8 sent the
  dictation to whichever thread was open at the end. *Check:* for each
  start/finish pair, list what `finish` reads from the current selection
  instead of from the start, and every tap that can change it in between.
  Extends L-537. *From:* omamessages #8, round 98, 2026-12-24.
- **L-1381. A recursive parser of received files needs a depth limit.**
  *Check:* build a file of 100,000 nested containers and run it through a
  release build on a 2 MB thread. *From:* omatel #3, round 98, 2026-12-24.
- **L-1380. A "metadata is removed" claim is tested with a format the code
  doesn't name.** The cleaner returned unknown formats unchanged, so a WebM
  left with its location while the docs said videos go without. *Check:* write
  a location into every container the picker offers (`ffmpeg -metadata
  location=...`), send each through the mock and grep the sent bytes; the
  default branch must refuse, not pass. *From:* omatel #3, round 98,
  2026-12-24.
- **L-1379. A pixel limit doesn't bound a PNG's memory.** A compressed color
  profile (`iCCP`) is inflated whole by the decoder: 388 KB of 10x10 pixels
  took 817 MB. *Check:* for any code that decodes received pictures, run a PNG
  with a 400 MB profile of zeros through it under `ulimit -v` and read VmHWM,
  besides the huge-dimension case. *From:* omamessages #3, round 98,
  2026-12-24.
- **L-1378. Code that deletes a user's file because a counter is zero is
  checked for data that skips the counter.** *Why:* omacam #12 counts only
  buffers with a timestamp; had a muxer written the others, a video with a
  picture would have been deleted. *Check:* list what the counter ignores (no
  timestamp, buffer lists, a probe on another pad), feed each to the real
  muxer, and see whether the file gets it. *From:* omacam #12, round 98,
  2026-12-24.
- **L-1377. A change to a shared crate's key function is checked with one
  consumer updated and the others not.** *Why:* omatel #9 is right on its own,
  but with only the agent updated, contacts saved without a country code stop
  matching their threads in the apps. *Check:* list the repositories that pin
  the crate (`git grep 'tag = ' origin/main -- Cargo.toml`), then compare the
  new key with the old consumer's reading of the same input. *From:* omatel #9,
  round 98, 2026-12-24.
- **L-1376. A status inferred from two reads is tried right after the command
  that changes it.** *Why:* #1580 infers "on" from a registration that can
  outlive AT+CFUN=0, and the radio-off action polls at once. *Check:* with the
  test's mock client, run the off action, then a poll with the old registration
  still reported; note how long the wrong answer lasts. *From:* #1580, round
  98, 2026-12-24.
- **L-1366. A state file offered as a guard is checked for which phones write
  it.** *Why:* A proposed fix for #636's power key race read `going-off`, which
  `omamobile-keys` writes only with `OMAMOBILE_POWER_KEY_ANDROID=1`; the 7 Pro
  never writes it. *Check:* `git grep -n '<file>' origin/main -- packages` for
  the writers, then the switch around each, then the device packages that set
  it. Extends L-989. *From:* #636, round 97, 2026-12-23.
- **L-1354. When a package starts to `provide` a capability, compare its files
  with those of the packages that already provide it.** *Why:*
  `omamobile-modem-policy` means "the modem's drivers are blacklisted", and
  dependents trust the name alone. *Check:* `git grep -n
  'provides=.*<capability>'`, then list what each provider ships for it.
  Extends L-1204 and L-938. *From:* #1548, round 96, 2026-12-23.
- **L-1353. A content-addressed store is tested by cutting its first write.**
  *Why:* #1002's modem store wrote straight to the final name, so an
  interrupted copy left a short object that refused every later good copy of
  the same digest; its interruption test checked only that no manifest
  appeared. *Check:* feed the store's write function a generator that raises
  half way, list what is left, then run a good copy of the same object. *From:*
  #1002, round 96, 2026-12-23.
- **L-1352. A pre-migration copy of private data needs an end date.** *Check:*
  for each backup a migration makes, find what deletes it, and whether a later
  deletion by the owner reaches it. *From:* omatel #3, rounds 95 and 96,
  2026-12-23.
- **L-1351. A "cleaned up later" sentence about a downgrade is tested by the
  whole round trip.** The downgrade drops the triggers that fill the cleanup
  list, so deletions made under the old version are never listed. *Check:*
  upgrade, downgrade, delete under the old version, upgrade again, list the
  leftovers on disk. *From:* omatel #3, round 96, 2026-12-23.
- **L-1350. A file path built from a row id is checked for id reuse.** SQLite
  reuses the highest id after a delete unless the column is `AUTOINCREMENT`; a
  deferred cleanup list then names a live file. *Check:* create, delete, create
  again with the same file name, run the sweep, and look for the live file.
  *From:* omatel #3, rounds 95 and 96, 2026-12-23.
- **L-1349. A daemon we would package is read for what it logs at its normal
  level, not only in debug.** mmsd-tng prints each message's subject and
  address with `g_message`. *Check:* `grep -n
  'g_message\|g_warning\|syslog\|printf'` over the source at the pinned tag,
  and name every line that carries message text, numbers or addresses. *From:*
  #936 with #697, round 96, 2026-12-23.
- **L-1348. A received file is opened by its sender's name and decoded by its
  declared type: check both.** *Check:* send a part named `photo.html` with
  type `image/jpeg` through the mock and follow it to the launcher (`gio info
  -a standard::content-type` on the stored name); list every decoder that runs
  before a tap, and feed it a small file with huge dimensions, reading time and
  peak memory. *From:* omatel #3 and omamessages #3, rounds 95 and 96,
  2026-12-23.
- **L-1347. A strength or volume cap is tabulated per event against the default
  theme before it is called safe.** #1552's 0.2 cap was chosen for a key tick
  the theme already set; its only effect was on calls, alarms and emergency
  alerts. *Check:* list each event's default magnitude in feedbackd's
  `data/default.json`, apply the clamp, and ask for a felt test of the ring and
  the alarm at the capped value. Extends L-705. *From:* #1552, round 96,
  2026-12-23.
- **L-1320. An app that starts to handle Back is walked through every state
  that ends when its window hides.** omacam #7 sends Back to the home screen,
  and the app stops recording when hidden. *Check:* read the app's suspend and
  focus handlers, list what they stop, and compare with the "Back is
  phone-wide" rule in the shell plugins' README. *From:* omacam #7, round 95,
  2026-12-22.
- **L-1319. A "falls back if it fails to start" claim is checked against when
  the element does its work.** omacam #4 falls back on an error seen right
  after PLAYING, but a V4L2 encoder negotiates and allocates at the first
  buffer. *Check:* for a live GStreamer pipeline, name which failures happen at
  open, at caps and at the first buffer, and which of them the fallback can
  see. *From:* omacam #4, round 95, 2026-12-22.
- **L-1318. A cargo feature switch in a shared crate is checked in the
  consumers' runtime, not only in the crate that asked for it.** omatel #6
  moves zbus to `tokio` in crates that Phone and Messages use from a GLib loop
  with no runtime. It is safe only because zbus 5.19 picks its backend at run
  time when both features are on. *Check:* read the locked version's feature
  selection (`grep -rn 'feature = "tokio"'
  <registry>/zbus-*/src/abstractions`), list which features the apps ask for,
  and run a small consumer with no runtime. *From:* omatel #6, round 95,
  2026-12-22.
- **L-1317. Turning "use it if it runs" into "start it" makes every caller
  wait, and turns the cleanup into a start.** omatel #5 swapped `has_owner` for
  "owned or activatable" in one helper: the answer page and the call state then
  waited up to 25 s for a daemon that hangs, and switching call audio off began
  starting the daemon. *Check:* list every caller, what runs after it, and
  whether it is an "off"; test with a service file whose `Exec` is `sleep 300`.
  *From:* omatel #5, round 95, 2026-12-22.
- **L-1316. A custom-drawn list loses the text-size setting, keyboard and
  screen reader without a failing test.** *Check:* when a PR replaces list
  widgets with a drawn one, grep for `set_absolute_size`, a key controller and
  accessible roles, and compare with what the old rows did. *From:* omaphone
  #5, round 95, 2026-12-22.
- **L-1315. A link in a received message asks before it opens.** The sender is
  unverified and the visit itself tells them the number is read. *Check:* in
  any app that shows received text, follow the tap to the launcher, and look
  for a user part and direction characters in the shown address. *From:*
  omamessages #2, round 95, 2026-12-22.
- **L-1314. A patch that removes an identifier from one log line is checked
  against every log line that prints a value derived from it.** *Why:* the IMSI
  left one line and stayed in four as part of the IMS identity. *Check:* find
  what is built from the identifier, then grep the log calls for those names.
  *From:* #1529, round 95, 2026-12-22.
- **L-1313. A fallback that drops one stream is checked for what the remaining
  one contains.** omacam #16 asks for a raw stream because the processed
  picture of that mode is unusable, and the older "no raw stream, carry on with
  the processed one" path then saves exactly that picture. *Check:* for a new
  mode that depends on an optional resource, follow the existing fallback for
  that resource and name what the user gets. *From:* omacam #16, round 95,
  2026-12-22.
- **L-1291. A new daemon that talks to a SIM or modem is grepped for the
  identifiers it logs by default.** *Check:* grep its log calls for IMSI, IMEI,
  MSISDN and number. *From:* #1529, round 94, 2026-12-21.
- **L-1290. A touch listener that resets its slot state is walked through a
  finger that is already down.** *Why:* the input core sends
  `ABS_MT_TRACKING_ID` only when it changes, so a reset to "up" loses the
  contact and its later "up". *Check:* for each reset call, list what the user
  may be touching at that moment and which event would restore the slot.
  *From:* kernel #456, round 94, 2026-12-21.
- **L-1289. A policy copied from another device's package is compared with that
  package's whole list of files for the unit, not only with the files the PR
  brings.** *Why:* #1532 says "the 7 Pro's files" and pins three of them with
  `cmp`, but the 7 Pro has a second sitd drop-in (the wait for ONLINE) that
  neither the PR nor its test names. *Check:* `git ls-tree -r --name-only
  origin/main packages/omamobile-device-<reference> | grep '<unit>\|modem'`
  against the same list at the head, and say what each missing file did.
  *From:* #1532, round 94, 2026-12-21.
- **L-1288. A second use of a modem request is checked against every other
  device's record of that request, for where its reply carries a refusal.**
  *Why:* #1530 checked only the SIT error of `SEND_SMS`; the Pixel 6 Pro's plan
  says the SIT error stays 0 and the cause sits at offset 249 of the reply. The
  simulator refused only by SIT error, so its test passed on a false "sent".
  *Check:* `git grep -n '<REQUEST NAME>\|0x<id>' origin/main --
  'device/*/*.md'`, then make the simulator answer the way the record says and
  read what the user is told. *From:* #1530, round 94, 2026-12-21.
- **L-1255. A setting a shared package leaves to Omarchy (DNS, a monitor's
  mode) is walked through every Omarchy script that writes or re-sends it, at
  the pinned version, and through what those scripts leave untouched.** #1147
  keys on `resolvectl dns`'s `Global:` line; `omarchy-dns` in 4.5.0-3 writes
  `DNS=` for three choices and nothing for DHCP, and changes only Wi-Fi and
  Ethernet connections in NetworkManager, which is why the leak was cellular's
  alone. On #1115 the author found that `omarchy-hyprland-monitor-clamshell`'s
  `sync_internal_scale` re-sends the panel with `mode = "preferred"` whenever
  the live scale differs from the configured one, which on husky undoes a 60
  Hz choice at every lock wake. *Check:* `bsdtar -xf` the signed omarchy
  package into scratch and grep its `usr/bin/omarchy-*` for every writer of
  the setting (resolved.conf, NetworkManager drop-ins, `nmcli connection
  modify`, `hl.monitor`, `keyword monitor`, `mode =`); for each, name the
  condition it runs on, what it keeps and which link types or devices it never
  reaches, and test that condition on the PR's device. Extends L-1234, L-1184
  and L-948. *From:* #1147, round 71, 2026-11-28, and #1115, round 73,
  2026-11-29.
- **L-1254. A shell PR for one phone that adds the shell's first import of a
  QML module is checked for whether every phone loads that file, because a
  module that fails to load takes the whole plugin down there.** #932's
  `LightDisc.qml` is the shell's first `import QtQuick.Shapes`, and
  `Fingerprint.qml` creates it unconditionally, so a 7T Pro feature changes
  what the 7 Pro's lock screen loads. *Check:* `git diff origin/main...<head>
  | grep '^+import '`; for each module, `git grep -n '<module>' origin/main --
  packages` (empty means new), then the package that owns the module's
  directory (`pacman -Qo`, or `pacman -Fl qt6-declarative | grep <module>`)
  against the shell's `depends`, and put the plugin's load into the reference
  phone's run. Extends L-491 and L-608. *From:* #932, round 72, 2026-11-29.
- **L-1253. A `manifest.json` field a PR reinterprets is checked in every
  reader of the manifest, the external installer first, because RELEASES §6
  makes one manifest serve the shell installer, the desktop app and the web
  page.** #1139 changed `install.product` to the bootloader's product name and
  `tools/install-phone` followed, while omamobile-installer's `manifest.rs`
  still requires `product == codename`. *Check:* `git diff <base> <head> --
  tools/bundle-manifest | grep '^[-+].*"'` for changed keys or values, then
  `gh api repos/omamobile/omamobile-installer/contents/core/src/manifest.rs
  --jq .content | base64 -d | grep -n '<key>'`, and put "a new key, or a
  change on both sides" to the maintainer. Extends L-791 and L-424. *From:*
  #1139, round 71, 2026-11-28.
- **L-1252. A package taken over from an upstream repository is checked for
  that repository's rebuild triggers, not only its sources.** #1113 copied
  Omarchy's quickshell PKGBUILD faithfully, but Omarchy's
  `.omarchy/package.json` rebuilds it on every Qt change (`rebuild_on`, 14
  rebuilds in five weeks) because it uses Qt's private API, while
  `tools/build-packages` rebuilds only on a version change; with `[omamobile]`
  first, the first Qt update would leave every phone on a stale build.
  *Check:* for a PR that adds `packages/<p>/` "derived from" another
  repository, read the upstream package's metadata (`gh api
  repos/<r>/contents/<dir>/.omarchy`, an Arch `.SRCINFO` or `.nvchecker`, a
  `rebuild_on`) and its recent `git log` for rebuild commits, and name what in
  our build replaces each trigger; `vercmp` our version against upstream's
  current one too. Extends L-1220 and L-959. *From:* #1113, round 71,
  2026-11-28.
- **L-1251. A comment or README line in a shared package that names a person's
  rule as the authority for a default is a finding, whoever the person is.**
  #1149's `StatusModel.js` called the cellular symbols one owner's rule, for
  which "any new one needs his explicit say-so", in a file every phone ships.
  *Check:* `git diff <base> <head> | grep -n -i "^+.*\(owner's
  rule\|say-so\|his \(choice\|rule\)\|her \(choice\|rule\)\|my rule\)"` over
  packages and docs; ask for the design and its reason instead, and put the
  decision to the maintainer. Extends L-224 and L-31. *From:* #1149, round 71,
  2026-11-28.
- **L-1250. A patch that starts setting a standard desktop signal (logind's
  `LockedHint` or `IdleHint`, the ScreenSaver interface) is grepped for its
  readers in the app repositories, not only this one.** #1145's patch 0038
  said nothing reads the hint without the new package; `omatel-agent` in the
  omatel repository already reads it and hides SMS text while locked by
  default, so the patch changes every phone with the phone apps. *Check:* `gh
  repo list derekross` for the app repositories, a shallow clone of each into
  the review folder and `grep -rn '<signal or property>'` (GitHub's code
  search found nothing); name each reader's default in the review. Extends
  L-1088 and L-1128. *From:* #1145, round 71, 2026-11-28.
- **L-1249. A Mesa build that adds a driver can change the other drivers'
  Vulkan binaries through the shared runtime, and the review names what
  changes.** #1140's Turnip sets `with_bvh`, which links the
  acceleration-structure and BVH code into the Vulkan runtime that every Mesa
  Vulkan driver uses, so `vulkan-panfrost` on the Pixels changes although no
  Mali source or option did; the GL side stays neutral because kmsro picks its
  driver by the render node's name. *Check:* for each driver a Mesa PR adds,
  `grep -n 'with_<driver>\|_drivers.contains' meson.build` in the pinned
  tarball for switches it sets that other drivers' code reads (`with_bvh`,
  `with_any_vk`, tool and layer switches), and read
  `src/gallium/winsys/kmsro/drm/kmsro_drm_winsys.c` for how the render driver
  is chosen. Extends L-60 and L-512. *From:* #1140, round 71, 2026-11-28.
- **L-1205. An empty flag file a device package ships for another open PR's
  unit is reviewed with that PR's `Condition*=` line, and the merge order is
  written both ways.** #946's `power-profile-off` is read only by #1045's
  `ConditionPathExists=!`; merged first it waits, merged second it leaves
  husky one boot window with two writers of the same CPU limits. *Check:* `git
  grep -n '<flag path>' origin/main <each open head>` for every reader, name
  the default each reader takes without the file, and say in both reviews what
  each order leaves on the device in between. Extends L-911 and L-639. *From:*
  #946 with #1045, round 69, 2026-11-26.
- **L-1204. When a device PR turns a guarded part on in its descriptor, the
  guard's package is checked in the device package's `depends`, not only in
  `ROOTFS_PACKAGES`, and the first owners are asked what their image had.**
  #1005 enabled panther's speaker amplifiers by `DTB_OVERLAYS` and added
  `omamobile-audio` (whose blacklist keeps the amplifier driver behind speaker
  protection) only to `ROOTFS_PACKAGES` and `optdepends`, while main's
  descriptor had no `ROOTFS_PACKAGES`, so no installed Pixel 7 had the guard.
  *Check:* for each overlay a device PR adds to `DTB_OVERLAYS`, name the
  module it lets autoload and `git grep -n 'blacklist <module>' origin/main --
  packages`; the package that ships that line must be in the device package's
  `depends=`. Extends L-442 and L-1125. *From:* #1005, round 69.
- **L-1203. A shared default that a module parameter overrides at use time is
  tested on the reference phone by writing the parameter, not by a kernel
  push.** #120's whole change is the default of a 0644 `int0_mask` read at
  every stream start; the 7 Pro kernel already had the code under it, so the
  PR's behaviour on that phone was one `echo` away, while the review had
  carried "needs a 7 Pro kernel with this commit" for 28 days. *Check:* when a
  shared-driver commit changes only a `module_param` default, find where the
  value is read (`grep -n '<param>'`), confirm the running kernel has the rest
  of the code (`git merge-base --is-ancestor`), and write the phone test as
  the parameter write, with the restore value. Extends L-858 and L-840.
  *From:* kernel #120, round 69.
- **L-1202. A brcmfmac condition widened from "the 4389 family" is checked
  against every board's endpoint id, not only the reference phone's.** Kernel
  #309's "chips on MSI are unchanged" missed the 9a's BCM4383
  (`pci14e4,4449`), which the family helper doesn't include. *Check:* `git
  grep -n 'pci14e4' github/omamobile -- arch/arm64/boot/dts/exynos/google/`
  and map each id through `brcm_hw_ids.h` to the helper the new condition
  uses. Extends L-464 and L-206. *From:* kernel #309, round 69, 2026-11-26.
- **L-1201. A charger-driver PR written for one phone is grepped for its board
  gate before its evidence is read, because the MAX77759 cell binds on four
  boards, the reference phone first.** Kernel #298's CHGIN debounce and wakeup
  source are in `max77759_init_irqhandler()` with no table lookup. *Check:*
  `git grep -n '"maxim,max77759"' github/omamobile -- arch/` for the boards,
  then for each new handler or PM call, the line that tests the board's data
  (`chg->info`, the per-board table) above it; none means a reference-phone
  change under §6.2. Extends L-997 and L-206. *From:* kernel #298, round 69,
  2026-11-26.
- **L-1163. An opt-in overlay that adds a node instead of only switching one
  on is read against CONTRIBUTING §6.1, and a reserved-memory node is checked
  for what it moves on every phone that boots the board without the overlay.**
  #1028's overlay carries a 256 MiB pool that panther keeps in its board DTS;
  added to the board always-on, it would have moved the 8 Pro's display pool
  to the edge of its window on every phone, while `fdt_scan_reserved_mem()`
  skips a child whose `status` is `disabled`, which gives the kernel-side node
  at no cost. *Check:* `grep -n '{$' <overlay>` for node bodies that aren't
  `&label` or `&{/path}` status flips; for a reserved-memory node, the boot
  log's `Reserved memory:` lines with and without it, and `git grep -n
  'device_is_available' drivers/of/of_reserved_mem.c`. Extends L-71, L-1060
  and L-777. *From:* #1028, round 67, 2026-11-24.
- **L-1129. A package file that is safe only on a fixed kernel is reviewed for
  the phones whose kernel doesn't come with the package.** On the 7 Pro the
  upower power-off drop-in and its kernel ship together; 8 Pro owners flash
  their own kernels, so #997's "ready once a tag exists" leaves every owner on
  an older kernel with a restart loop at 3 % that spends slot B's tries.
  *Check:* for a device package change whose README says "needs kernel X",
  `grep -n 'linux-omamobile\|KERNEL' device/<x>/device.conf
  packages/omamobile-device-<x>/PKGBUILD` for whether the kernel reaches the
  phone through a package; if not, ask what the package can read from the
  running kernel, or put the gate to the maintainer. Extends L-1006 and L-868.
  *From:* #997, round 66, 2026-11-23.
- **L-1128. "Where daemon X runs" in a shared package is a list of phones, and
  the reference phone is usually on it.** #996 described its new path as the
  9a's, with "phones without sitd unchanged"; the 7 Pro starts sitd at every
  boot, so it was the first phone reached, against its own plan's radio off/on
  limit. *Check:* for a condition on a daemon, a file in `/run` or an
  installed package, `git grep -n '<unit or file>' origin/main --
  'packages/omamobile-device-*'` for the device packages that start or ship
  it, and name the phones in the review. Extends L-989 and L-608. *From:*
  #996, round 66, 2026-11-23.
- **L-1127. Before calling a package "unprotected" by a removal guard, its
  `Required By` is read through the image's meta-packages.** In #1015's review
  the Phone, Messages and Camera apps matched neither the protected globs nor
  Omarchy's defaults and read as removable; `omamobile-apps` depends on all
  three, so the guard's "required by" refusal keeps them, and the finding
  shrank to a hardening note. *Check:* for each package a guard's lists miss,
  `git grep -n '<name>' origin/main -- 'packages/*/PKGBUILD'` for a `depends=`
  that names it, and say which rule refuses it. Extends L-639 and L-442.
  *From:* #1015 (a near miss in drafting), round 66, 2026-11-23.
- **L-1094. A draft that adds a module for a device node is grepped on main
  for another module of the same name or node.** #374's `aoc_tuning.py` in
  `omamobile-modem-sit` and main's `aoc_tuning.py` in
  `omamobile-speaker-tuning` both open the AoC's audio tuning node and its
  bulk nodes, each with its own in-process lock or none; four rounds of
  reviews never set the two side by side. *Check:* `git ls-tree -r --name-only
  origin/main | grep '<basename>'` and `git grep -n '<device node>'
  origin/main -- packages` for every new file that opens a `/dev` node; list
  which packages a phone can have installed together, and ask for a shared
  port or a sentence saying why they can't meet. Extends L-709, L-987 and
  L-720. *From:* #374, round 64, 2026-11-21.
- **L-1070. A unit ordered after a service that only one device package ships
  is unordered everywhere else.** `omamobile-fp.service` relied on
  `After=omamobile-aoc.service` to have Trusty's device; panther has no such
  unit, so the ordering was empty there and a path condition raced udev.
  *Check:* for each `After=` in a shared package's unit, `git ls-tree -r
  origin/main packages | grep <unit>` and list the device packages without it.
  Extends L-607. *From:* #903, round 63, 2026-11-20.
- **L-1039. "It changes no driver" is not true of a hardening option: a config
  line that adds run-time checks is a change to every driver the check covers,
  and gets a boot on the reference phone with those drivers exercised.**
  #939's four lines turn silent overruns in the AoC, CPIF and Trusty user-copy
  paths into a `BUG()` at boot. *Check:* diff the built `.config` at base and
  head; for each new `=y`, name what it does at run time and the failure it
  produces (BUG, WARN, cost only), list our drivers on that path from the
  base's own additions grepped for `copy_to_user` and the like, compare with
  Google's `gki_defconfig`, and write the dmesg grep into the runbook. Extends
  L-369, L-393 and L-51. *From:* #939, round 63, 2026-11-20.
- **L-1038. A config line for an unmerged kernel PR is inert only until that
  PR merges, so it is reviewed as "what does the first release kernel after
  the merge do on each phone", and it merges after the kernel PR.** #938's two
  symbols change nothing on the published kernel (identical `.config`), yet on
  main they would have turned kernel #279's devfreq on for the Pixel 7 at the
  next release without a decision here. *Check:* build `defconfig` plus the
  fragment at base and head on `github/omamobile` and diff the `.config`; if
  it is empty, read the kernel PR for how the driver binds on each board (an
  MFD cell with a platform alias loads the module on the reference phone even
  with no DT node; an OF-only alias behind a disabled node doesn't) and name
  the phone that changes. Extends L-394, L-149 and L-50. *From:* #938 with
  kernel #278 and #279, round 63, 2026-11-20.
- **L-1019. A new tuning file or sensor helper is checked against every phone
  that lists the same sensor model, not only the reference phone.** #934's
  `imx481.yaml` serves one phone's ultrawide and another's telephoto. *Check:*
  `git grep -n -i '<model>' origin/main -- device docs/DEVICES.md` for each
  model a libcamera patch names. Extends L-534. *From:* #934, round 63,
  2026-11-20.

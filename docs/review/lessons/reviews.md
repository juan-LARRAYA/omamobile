<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Reviews and merging (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1405. "Test before I merge" is checked against what a merge ships.**
  *Why:* two omacam PRs waited on a Pixel 7 Pro run although omamobile pins
  omacam's release by checksum, so the run belongs before the release. *Check:*
  read `source=` in the consumer's PKGBUILD on main; a pinned tag means the run
  gates the release, while a package built from main daily means it gates the
  merge. *From:* omacam #12 and #16, round 98, 2026-12-24.
- **L-1404. When a commit says "based on" someone's patch and links it, compare
  the added lines with the linked patch before accepting the credit.** *Why:*
  #459's driver commit is 116 of 116 lines the linked patch under another
  author, and our first review asked only for a link. *Check:* sort the added
  lines of both and count them with `comm -12`; if nearly all match, the
  original author stays the author and signs off. *From:* kernel #459, round
  98, 2026-12-24.
- **L-1371. A squash subject that names a version is compared with the file it
  lands, and the next PR claiming that number is checked for a silent merge.**
  *Why:* #1553 landed as "0.1.40" with the file at 0.1.39. Until #1560 the
  change reached no phone already on 0.1.39, and once #1560 had corrected the
  file, #1558's own 0.1.40 would have merged with no conflict and shipped new
  contents under a used number. *Check:* after each squash, `git show
  origin/main:packages/<p>/version` against the subject; then `gh pr list
  --state open` for heads whose file equals it, and simulate them on the
  corrected main. Extends L-263, L-404 and L-967. *From:* #1558 with #1553 and
  #1560, round 97, 2026-12-23.
- **L-1361. A device-only draft is re-checked each round for its first shared
  file.** *Why:* #1002 stayed under `device/grizzly/` for many rounds, then its
  last commit added a branch to `tools/nv-backup`, which every release bundle
  ships without the script it calls. *Check:* `git diff --stat
  origin/main...<head> -- bin tools tests rootfs initramfs packages` first, and
  run a changed bundled tool from a folder holding only `make-bundle`'s files.
  Extends L-497 and L-1257. *From:* #1002, round 96, 2026-12-23.
- **L-1360. Pull requests that each add one row to the same list are checked
  for counts that merge without a conflict.** Six Settings pages each raise the
  same `rows().size()` numbers by one, to the same text, so git merges two of
  them cleanly and leaves a count that is one short; a resource both add is
  listed twice. *Check:* `git merge-tree --write-tree <a> <b>`, then `git show
  <tree>:<test>` for the count and `sort | uniq -d` over the resource list.
  Extends L-404 and L-384. *From:* #630, #1007, #1009 and #1022, round 96,
  2026-12-23.
- **L-1340. A PR's head on GitHub is compared with the contributor's branch
  when the description names a commit.** omacam #12 describes `ff60c0e`, but
  `refs/pull/12/head` stayed at `5b063fe` with mergeability "UNKNOWN", so a
  merge would have dropped the described fix. *Check:* `git ls-remote <fork>
  <branch>` against `git ls-remote origin refs/pull/N/head`; where they differ,
  review both and ask for a new push. *From:* omacam #12, round 95, 2026-12-22.
- **L-1339. For a shared fix inside a device stack, try each commit on today's
  base and ask for the ones that apply as a separate PR.** *Why:* #464's Wi-Fi
  fixes help every Broadcom phone but were behind 111 unrelated commits.
  *Check:* `git apply --3way` each shared commit in a scratch worktree of the
  base. *From:* kernel #464, round 95, 2026-12-22.
- **L-1338. A clean merge on main's tip can still revert another device's
  row.** *Why:* this branch's parent is main's tip, so there was no conflict
  and CI was green, yet it carried an older DEVICES.md and undid the Pixel 7's
  row from #1526 and #1532; our own first pass called it clean. *Check:*
  compare docs/DEVICES.md row by row between origin/main and the head, and
  question every row the title doesn't name. *From:* #1544, round 95,
  2026-12-22.
- **L-1337. A new device package is compared with every open device pull
  request, not only the ones it names.** *Why:* this one credited two and had
  copied most of a script from a third. *Check:* `gh pr list --state open
  --json number,files` for other heads that add an `omamobile-device-*`
  package, then `diff` each script of the same name. *From:* #1537, round 95,
  2026-12-22.
- **L-1336. After a split, the original pull request is checked for still
  carrying the split part.** *Check:* compare the file lists of both. *From:*
  #1529, #1544, round 95, 2026-12-22.
- **L-1335. A third version of a chip already covered by an order decision
  isn't covered by it; the review says which additions each version has.**
  Kernel #459 arrived four days after "originals land first" was decided for
  #390 and #418, from an independent source. *Check:* for a new-chip pull
  request, `gh pr list` for the PCI id or compatible, diff the match tables and
  quirks of each version, and list what only each one has before proposing an
  order. Extends L-720, L-923 and L-1004. *From:* kernel #459 with #390, #386,
  #418 and #423, round 95, 2026-12-22.
- **L-1334. A hand-over offer says what the work is for, not only what is left
  to fix.** Our 12-22 comment on kernel #255 gave a new taker six exact points;
  their answer was yes, and "i would love to have more of a goal". *Check:*
  before posting a list to someone who didn't write the patch, put one sentence
  on top that says what a phone's owner gains, name the smallest first step,
  and say which item is the one that unblocks it. Extends L-910. *From:* kernel
  #255, round 95, 2026-12-22.
- **L-1306. When an author hands a patch on, the review writes the taker's list
  from the thread: start commit, what to drop, who stays author, which
  sign-offs, what must land first and whose runs are owed.** On kernel #255
  those facts were spread over three reviews and a tester's report, and the
  offer ("this patch") left three sibling PRs unclear. *Check:* list the
  author's other open PRs the patch depends on and ask whether the offer covers
  them; run `git merge-tree` for each on today's base; name the exact
  conflicting block. Extends L-910. *From:* kernel #255, round 94, 2026-12-21.
- **L-1305. Two open PRs on one package can merge as text and still fail each
  other's tests.** *Why:* #997's test forbids any file in `/etc/UPower` and
  #1355 installs one; `merge-tree` shows only a small conflict in `install`.
  *Check:* when two open PRs touch the same package and subject, resolve them
  together in a scratch worktree and run the package's `test/all`, then put the
  narrowed assertion in the second PR's review. Extends L-104. *From:* #997
  with #1355, round 94, 2026-12-21.
- **L-1304. When a contributor's second board file for a phone arrives, the
  reply to it and the review of the first one are written together, and every
  earlier "wait for #N" to that contributor is listed.** We had told #425, #427
  and #428 that the komodo parts wait for #276; a month of silence there later,
  the same contributor sent a fuller board file, and four PRs now depend on its
  compatible. *Check:* `git grep` the compatible over the open heads for what
  depends on it, `gh pr list --search <codename>` in both repositories, and the
  last author comment's date on the first PR; put the decision and all threads
  it touches in one entry of the maintainer's list. Extends L-1175 and L-1191.
  *From:* kernel #454 with #276, round 94, 2026-12-21.
- **L-1303. When a tester reports a blob id for a file they resolved by hand,
  resolve the same conflict in review and compare the ids.** Kernel #263 on
  #438 conflicted on two pairs of adjacent lines; the resolution here gave the
  blob nesmeck had booted, which turned "tested on some combination" into "the
  file that will land has run". *Check:* `git merge-tree`, keep both sides,
  `git hash-object`, and compare with the id in the report. Extends L-45 and
  L-547. *From:* kernel #263 with #438, round 94, 2026-12-21.
- **L-1302. Two pull requests that write the same new version merge without a
  conflict.** *Why:* `git merge-tree` says #1534 and #1322 are clean, because
  both turn 0.1.20 into 0.1.21, while #1532's 0.1.22 conflicts with each. A
  clean merge hides exactly the collision that matters. *Check:* list the
  claimed numbers with `gh pr list --json number,files` filtered on
  `packages/<p>/version` and read each head's file, whatever merge-tree says.
  *From:* #1534 with #1322, round 94, 2026-12-21.
- **L-1277. A user-facing line that a decision asks for goes where the
  affected owner would look, and a request for it posted in another PR's
  thread is repeated, as the exact edit, in the owning PR's own thread in the
  next round.** #1147's decision asked for a line in "the README and the DNS
  page"; the reply put it in a unit comment and a developer table, because the
  package has no README and #1148 owns the page. Round 72 then asked for the
  page's line on #1147, "in #1148"; #1148's author had pushed three hours
  earlier and never saw it, and a "hold for #1147" verdict there would have
  waited on a change nobody had asked of him. *Check:* for each "say it in a
  line" in a decision, name the surface the owner sees when it goes wrong (a
  page, a notification, the release notes) and `gh pr list --search '<that
  file>'` for the PR that owns it; then, for each open PR, grep our posted
  comments on the round's other PRs (`r<N>/post/*.md`) for `#<this PR>`, and
  carry each request into this PR's draft. Extends L-1182, L-1176 and L-1175.
  *From:* #1147 with #1148, rounds 72 and 73, 2026-11-29.
- **L-1276. When a contributor asks for a PR to be closed after a decision
  goes against it, the review checks which of the author's open PRs stack on
  it and says in each what follows.** #1109's author declined the data-only
  switch and said #1149 stops with it, while #1158, stacked on both, carries
  #1109's commit too, so a squash of #1158 as it stood would have landed the
  declined radio switch under a title about symbols. *Check:* `git merge-base
  --is-ancestor <declined head> <each open head>` over `gh pr list --author
  <login>`, and for each hit name the commits it carries and whether a rebase
  onto main leaves its own change whole (`git merge-tree --merge-base=<parent>
  origin/main <its commit>`). Extends L-1231 and L-844. *From:* #1109 with
  #1149 and #1158, round 72, 2026-11-29.
- **L-1275. A patch that waits behind other open patches for the same package
  is applied, in review, on top of each one ahead of it in the decided order,
  not only on the release tarball.** #989's patch applied at `--fuzz=0` to
  Hyprland 0.57.0 and on main's 0001 to 0003, and failed once #786's 0004,
  ahead of it in the agreed order, added a line in its hunk's context in
  `Touch.cpp`; `merge-tree` can't see this, since the two are different new
  files. *Check:* for each open PR ahead in the order, list the source files
  its patches touch (`grep '^+++ ' <patch>`), and for any overlap fetch those
  files at the packaged tag (`gh api
  repos/<upstream>/contents/<f>?ref=<tag>`), apply the earlier patch, then
  this one with `--fuzz=0`; hand over the resolved hunk. Extends L-512, L-940
  and L-104. *From:* #989 with #786, round 71, 2026-11-28.
- **L-1274. When a contributor declines a requested gate and offers a
  packaging floor instead, the floor is checked against the sibling PR's
  published state, not only against the precedent.** #1109's `conflicts=`
  against an older modem-sit is enough only because #995's sitd publishes
  `radio` from its own radio off, which is the field the card reads; a floor
  on a sitd that published only `radio_choice` would have kept the original
  bug. *Check:* for each field the consumer reads, `git grep -n '<field>'
  <provider's head>`, and confirm that the provider's versions below the floor
  are the ones that lack it. Extends L-911 and L-1134. *From:* #1109 with
  #995, round 71, 2026-11-28.
- **L-1273. Twin PRs are compared by merging each with the third PR they both
  have to live with, and running the suite on the clean combination.** #919
  merged with #1072's head without a conflict, and the combined
  `tests/storage-guard` passed 65 cases, while #1074 conflicted with it; that,
  more than either diff alone, said which twin rebases for free. *Check:* `git
  merge-tree --write-tree <twin> <third>` for each twin, `commit-tree` the
  clean ones into a scratch ref, run the suite in a worktree of it, and put
  the result in both twins' reviews. Extends L-1191, L-1104 and L-478. *From:*
  #1074 with #919 and #1072, round 71, 2026-11-28.
- **L-1236. A notes entry added by a fix-up push is read in the rendered file,
  not only in the diff.** #829's new section sat between two rows of an
  existing table, so the diff read as a clean addition and the render cut the
  table in two. *Check:* for each new `## ` heading a docs push adds, `grep -n
  -B1 -A1 '^## <title>'` the head's file and look for a `|` line on both
  sides. Extends L-770. *From:* #829, round 69.
- **L-1235. A second fix for a symptom whose first fix waits on our own run is
  answered with the run, not a second wait.** #1079 re-did #423's one-line
  udev fix three weeks later because #423 had sat since 11-05 behind a 7 Pro
  check the maintainer took on; L-469 (from #423's review) already named the
  bug. *Check:* at each round, `grep -rn '#<N>' docs/review/lessons` for open
  PRs a lesson cites, and for each PR whose only open step is our run, list it
  at the top of the round's maintainer list with the run written out. Extends
  L-923, L-840 and L-686. *From:* #1079 with #423, round 69, 2026-11-26.
- **L-1234. A shell setting that Omarchy's own display or settings panels
  already offer is checked for Omarchy's writer before the PR's, and every
  open PR that writes the same file is listed.** #1104 reimplemented
  `omarchy-display-text-size` (shipped in 4.5, behind Omarchy's display panel)
  with a store of its own, while #1003 drives the same command from Settings;
  three writers and two stores, found by grepping the pinned package's
  `shell/plugins/panels` for the file the PR writes. *Check:* `grep -rn '<the
  config file or key>' <extracted omarchy
  package>/usr/share/omarchy/shell/plugins/panels <...>/usr/bin` and `gh pr
  list --search '<the setting>'` before reading the PR's code; put "one
  writer" to the maintainer when there are two. Extends L-948 and L-987.
  *From:* #1104 with #1003, round 69.
- **L-1233. A config line that a board change needs at boot merges before the
  board change, even though the line is inert alone, and the two PRs become
  one merge step.** L-1038's order ("after the kernel PR") is for a line that
  turns new behaviour on. Kernel #118 adds `phys` to the PHY of the 9a's only
  USB link, so the PHY waits for the repeater, and #1058's `=y` is what keeps
  the initramfs USB alive then. merge_config drops an unknown symbol with a
  warning, so the config PR can land first, while a release kernel built from
  the tip between the board commit and the config line would have no gadget
  and burn slot B's ABL tries. *Check:* for a fragment PR tied to a kernel PR,
  ask which of the two, merged alone into a release kernel, breaks a phone;
  that one goes second. For a new `phys`, `*-supply` or `power-domains` on a
  link node, find the provider's Kconfig symbol in
  `kernel/configs/omamobile.config` on main; if it is in an open omamobile PR,
  put both in one merge step, written as "before any build from the tip".
  Extends L-1038, L-678 and L-37. *From:* #1058 with kernel #107 and #118,
  round 69.
- **L-1232. A device PR that grows by commits after it is opened is read for
  each shared file the late commits touch, against the decisions already made
  about that file.** #1070's later commits added a 10 s `userdata` wait to
  `initramfs/init` and three linux-msm packages to the nightly `ORDER`, both
  after the maintainer's decisions on #993 (the guard in its own PR) and #931
  (linux-msm userspace built only when named). *Check:* `git log --format='%h
  %cI %s' <first reviewed head or base>..<head> -- initramfs bin tools rootfs
  'packages/*/PKGBUILD'`, then grep r66/decide and the recent decision
  comments for each file's name. Extends L-1187 and L-368. *From:* #1070,
  round 69, 2026-11-26.
- **L-1231. A fix to another contributor's open PR carried in a stacked PR is
  asked into the PR it fixes.** #276 carries `cb113eb7`, a change to #273's
  Fold file, so a rebase merge would land the Fold's fix under the 9 Pro XL's
  PR and leave #273's own head broken. *Check:* `git log --format='%h %s'
  <bottom head>..<top head> -- <files only the bottom adds>`; each hit goes to
  the bottom PR or to the maintainer's landing of it. Extends L-610 and L-844.
  *From:* kernel #276 with #273, round 69.
- **L-1230. A board PR that answers a review by dropping a driver hunk is read
  for what the dropped hunk was carrying on that board.** #276's DECON
  compatible came out as asked, and with it komodo's mode table, so the head's
  gs-decon refuses komodo's 1344x2992 handoff at probe, while the description
  and the matrix still quote the predecessor tree's DSI-1 at 1344x2992.
  *Check:* for each hunk a rework removes, `git grep` the base for the data
  the board now falls back to (`*_decon_data.modes`), walk the probe's check
  with the board's values, and ask the commit message to name the interim
  state. Extends L-45 and L-490. *From:* kernel #276, round 69.
- **L-1229. When a contributor drops a patch from a branch, the review diffs
  the shared files against the last head that had it, because a fix that rode
  on it can go with it while the change it compensated for stays.** #1092's
  `b63401ca` trusted devices after an accepted incoming pairing, needed only
  because the first commit made `AuthorizeService` Trusted-only; dropping 0036
  reverted the trust step and kept the restriction, so a car's services were
  refused right after pairing. *Check:* for each "drops 0036/0037"-style
  commit, `git diff <last head with the patch> <head> -- <every file outside
  the dropped patch>` and read each removed hunk against the commits that
  stayed. Extends L-919 and L-183. *From:* #1092, round 69.
- **L-1183. A gate keyed on a field that another unmerged PR adds leaves the
  second PR inert on merge, so its phone run belongs in the first PR's run.**
  #996's tile takes its new path only when #995's `radio_choice` is in sitd's
  state; merged first it changes nothing, and the 7 Pro gets the new tile the
  day #995 lands, under #995's run, which tested only the CLI. *Check:* for a
  PR whose new path keys on another open PR's output, `git grep -n '<field>'
  origin/main` (empty) and the same in the other head; add the second PR's
  user-facing step to the first PR's runbook and order the merges "first, run,
  second". Extends L-1038 and L-911. *From:* #996 with #995, round 68,
  2026-11-25.
- **L-1182. A contributor's plan to land a blocker "in a follow-up once this
  one is in" is read against the decision that made it a blocker.** On #1001
  the decision was no hotspot whose clients can reach the home network before
  the isolation follow-up, and the author's plan put that follow-up after this
  PR and bundled it with a new VPN feature. *Check:* for each "follow-up after
  this merges" in a reply, find the decision or blocking point it answers and
  say whether its order fits; ask for a new feature in the same follow-up to
  be split from the blocker. Extends L-519 and L-887. *From:* #1001, round 68,
  2026-11-25.
- **L-1181. A two-dot diff of a shared tool against main, on a branch with an
  old base, shows main's own later changes as the PR's.** `git diff
  origin/main <head> -- tools/build-packages tests/stage-boot-files` on #1025
  looked like a revert of the rename and of #1033's staging checks; against
  the merge base the PR's change was 14 lines. *Check:* for any `tools/` or
  `tests/` file a stale branch touches, read `git diff $(git merge-base
  origin/main <head>) <head> -- <file>` (or `origin/main...<head>`) before
  reporting a removed check, and `git merge-tree origin/main <head>` for what
  the merge would keep. Extends L-790 (whose two-dot diff is right only when
  the merge base is main's tip) and L-1028. *From:* #1025, round 68 (a near
  miss in drafting), 2026-11-25.
- **L-1177. When main is merged into a contributor's branch after another bump
  of the same package, the version file is read again before the squash.**
  #905 was merged as `omamobile-shell` 0.2.143, but in the merge its version
  file had silently taken main's 0.2.142 (#1036 fixed it). *Check:* after the
  merge and before `gh pr merge --squash`, compare `git show
  HEAD:packages/<p>/version` with `git show origin/main:packages/<p>/version`
  and with the number the PR names; the head's must be the higher. Extends
  L-404 and L-12. *From:* #905 and #1036, the maintainer's assistant,
  2026-11-24.
- **L-1176. When a decision and the contributor's reply cross by minutes, the
  next comment says so and turns the decision into the exact edit.** #1005's
  author wrote "I'll wait for your call; say so and I'll split" four minutes
  after the decision was posted, so a bare "see the decision" would cost a
  round; the edit itself (two variables in two files, and why the AoC still
  has Trusty) is what lets him act on it. *Check:* compare the decision
  comment's `createdAt` with each later author comment; when the reply doesn't
  refer to it, put the decision's consequence into concrete file changes in
  the draft, tried once in scratch. Extends L-124 and L-520. *From:* #1005,
  round 67, 2026-11-24.
- **L-1175. When the maintainer says in one twin's thread which twin he
  expects to take, the same sentence goes into the other twin's thread in the
  same round, and a later rework of the other is read as a sign it didn't.**
  On 11-18 #886's review said "I expect to take this one and credit #727's
  find"; #727's thread heard nothing, and its author reworked it on 11-24 to
  the round-56 points. *Check:* for each pair L-923 finds, `gh api
  repos/<r>/issues/<n>/comments --jq
  '.[]|select(.user.login=="<maintainer>")|.created_at'` on both, and compare
  the last maintainer comment's date on each with the twin decision. Extends
  L-923 and L-910. *From:* #727 with #886, round 67, 2026-11-24.
- **L-1153. A device plan's "before X comes to a PR" item is grepped when X
  arrives from another contributor.** The tegu SLEEP-PLAN's "What is left"
  item 4 asked for zuma's missing `pmu_cpuhp` handshake to be compared with
  gs101's before idle states reached a PR; kernel #280 brought them without
  it, and the plan's own sentence made that a question for the maintainer, not
  a note. *Check:* `git grep -n -i 'before .* comes\? to a PR\|before .*
  lands' origin/main -- device/<codename>/` for the feature's words at the
  start of any board PR on that device. Extends L-845 and L-723. *From:*
  kernel #280, round 66, 2026-11-23.
- **L-1152. A package comment that names a driver option's effect is re-read,
  in every open PR that repeats it, when a kernel issue shows the option isn't
  enforced.** Kernel #288 (the 8a's input limit not kept, `NO_AUTOIBUS` clear)
  landed between #899's push and this round; the same author fixed the
  sentence in `tools/husky-deadman` (#1008) that evening, while #899's
  `omamobile-charger.conf` and README still call `default_ilim_ua` a 500 mA
  input limit. *Check:* for a new kernel issue about a module parameter, `gh
  pr list --search '<parameter>'` and `git grep -n '<parameter>'` over the
  open heads' `packages/*/vendor/modprobe.d` and READMEs, and carry the issue
  into each review of the round. Extends L-1046 and L-957. *From:* #899 with
  #1008 and kernel #288, round 66, 2026-11-23.
- **L-1151. Two open PRs that place a new item at the same QML anchor
  expression collide on screen, whatever git says.** #994 moves the unread
  count to `callChipPill.visible ? callChipPill.right : clockText.right`;
  #1014 puts a recording chip at the identical expression with `z: 2`. Git
  reported a conflict only because #994 also moved a block; a resolution that
  kept both PRs' lines would compile and draw one item over the other.
  *Check:* for a shell PR that adds or moves an item by `anchors.*:`, `git
  grep -nF '<the anchor expression>'` over every open head that touches the
  same QML file, and write the chained anchor into both reviews. Extends L-104
  and L-722. *From:* #994 with #1014, round 66, 2026-11-23.
- **L-1117. Agreeing on "one helper for both" moves three things besides the
  code: an optional dependency becomes a versioned one, the helper's
  exit-status protocol has to be mapped to the caller's result format, and the
  merge order is fixed.** On #630 the page's `optdepends` on the shell, the
  runner's JSON-only reading of results and #954's status 75 would each have
  surfaced one round apart if only "drop the page's own copy" had been
  confirmed. *Check:* when confirming a consolidation, list the caller's
  `depends`, how it reads results, and each exit status and stream of the
  helper, in the same comment. Extends L-987, L-819 and L-911. *From:* #630
  with #954, round 65, 2026-11-21.
- **L-1116. When a contributor declines to delete a secret from an edit
  history, the review stops asking and puts the admin's own delete to the
  maintainer, with the author's reason beside it.** #630's author answered the
  third request with a plain no (a throwaway value on a development phone); a
  fourth request would only repeat the earlier rounds, while L-930 already
  says an admin can remove one revision without the author. *Check:* re-read
  the history through the API with the digits masked, name the revision by its
  timestamp, and write the two options (delete it yourself, or close the point
  on the author's word) into the maintainer's list, not into another request.
  Extends L-930 and L-688. *From:* #630, round 65, 2026-11-21.
- **L-1104. Two follow-ups invited in one review, on one function, conflict
  with each other; say the order when inviting them.** Round 63 named two gaps
  in `scan_identifiers`; the two PRs arrived an hour apart, each clean against
  main, and conflict on the line both needed. *Check:* when a review invites
  more than one follow-up in the same function, name which goes first, and at
  the next round build the combination once and run both PRs' tests on it.
  Extends L-104 and L-253. *From:* #959 with #961, round 64, 2026-11-21.
- **L-1103. A request for a run on a contributor's phone is checked against
  every hold we have placed on that phone.** Kernel #218's "one more boot" and
  #839's first-boot test both wait behind the pause asked on #714; a review
  that repeats the request without naming the hold asks for something its own
  author has forbidden. *Check:* before writing "please run", `gh pr list
  --author <login>` in both repositories and grep our last comments for
  "don't", "pause" and "until I"; name the hold and the order in the comment.
  Extends L-1044, L-557 and L-284. *From:* kernel #218 with #714 and #839,
  round 64, 2026-11-21.
- **L-1102. When a contributor repairs an undone commit by cherry-picking it
  back, the proof is the patch id, and the squash body is written by hand.**
  #917's re-applied commit and main's original have one `git patch-id
  --stable`, which closes L-1028's point in one line; but a COMMIT_MESSAGES
  squash would then land that commit's subject, body and trailers a second
  time under another PR's title, and credit its author for a change main
  already has. *Check:* `git show <c> | git patch-id --stable` for both; `git
  log --format='%an %s%n%(trailers:only)' base..head`; leave the re-applied
  commit's message and trailers out of the squash body. Extends L-1028, L-312
  and L-481. *From:* #917, round 64, 2026-11-21.
- **L-1101. A conflict in a one-line-per-device table is first asked "which
  row did main change?"; it can be the neighbour's.** #912's `docs/DEVICES.md`
  conflict read as "#912 and something else both changed the 9a's row";
  per-cell hashes at the base, main and the head showed main had changed no
  cell of it, only the Pixel 8 Pro's row on the next line, which git folds
  into the same hunk. *Check:* `git diff <merge-base> origin/main --
  docs/DEVICES.md | grep '^[-+]' | cut -c1-60` before writing who collides
  with whom, then the per-cell compare of L-836; the resolution is then
  "main's file with the PR's row". Extends L-836 and C-43. *From:* #912, round
  64, 2026-11-21.
- **L-1085. A round's brief can call a PR unreviewed when an earlier round
  posted on it; the thread decides.** Kernel #261 was listed as "no review";
  its thread held a posted review of the same head from two days before.
  *Check:* `gh api repos/<r>/pulls/N/reviews` and the earlier rounds' posted
  files before starting a full first review, then review what changed since.
  Extends L-34. *From:* kernel #261, round 63, 2026-11-20.

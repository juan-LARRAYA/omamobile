<!-- SPDX-License-Identifier: MIT -->
# Pixel 8 Pro modem: what works and what doesn't (husky, Samsung S5300)

Last updated 2026-12-25. Everything here is from runs up to 2026-12-20.

**These are test builds.** None of this ran on the published kernel and packages, and the published kernel has no modem nodes for husky. All of it is from my one phone, on my own kernel and my own modem packages, and every call and text was between my own two lines. Don't rely on it for calls, and never for emergency calls.

The bring-up steps up to 11-07 are in [device/husky/MODEM-PLAN.md](../device/husky/MODEM-PLAN.md). Its "never" list (`cbd`, `rfsd`, a SIM) was for those stages, the later runs here did use them. The work as a whole is tracked in [#1271](https://github.com/omamobile/omamobile/issues/1271).

## Short version

| What | State | Detail |
| --- | --- | --- |
| 4G registration | works | home network in about 2 s on a good run; needs the right APN for the attach |
| Mobile data | works | browser with Wi-Fi off; about 125 and 190 Mbit/s in two tests; IPv4 only |
| Incoming texts | works | few tried |
| Outgoing texts | works by the second route | refused over IMS; sent with the older non-IMS request (CS domain) while on LTE, it arrived in 3.6 s; one text each |
| Outgoing calls (VoLTE) | unreliable | 12 of 17 rang, one held 120 s |
| Incoming calls (VoLTE) | unreliable | 4 of 7 rang, 2 of those were answered |
| 8 Pro mic in a call | works | the other phone heard it |
| Hearing the other side on the 8 Pro | never yet | see below |
| 5G, 2G calls, eSIM | never tried | see below |

## What I ran it on

- Kernel `7.3.0-rc6-omamobile-push1-huskyall4-g54943f75538a`, local, based on upstream from 12-06. It has the zuma AoC series ([kernel #313](https://github.com/omamobile/linux-omamobile/pull/313)) and other husky work that isn't merged.
- For the modem it also has the `pcie_0` controller, its PHY, and the modem and CPIF nodes. No PR has these yet.
- A test `cpif.ko` with extra logging and a switch, `pin_link`, that keeps the PCIe link to the modem powered.
- Local builds of `omamobile-modem-sit` (last one `0.3.59.husky1220all-12`) and `omamobile-mmd`. My first runs were test scripts, not packages.
- The phone's own vendor `cbd` and `rfsd` start the modem. No Android RIL runs.

## What works

- **Data.** Ping was about 28 ms. IPv6 has no default route.
- **IMS registration (VoLTE).** It only started after I brought up the rmnet interface of the IMS connection. It doesn't register every time.
- **Calls out.** The longest one held 120 s, until my script hung up.
- **Calls in.** The first one I answered was on 12-20.
- **Mic.** I heard myself on the other phone, with speech up to about 7 kHz. At the normal gain it was very quiet. With +12 dB it was loud, but I was shouting on that take, so the right gain is open.

## What is unreliable

I counted these from my boot log, 12-19 to 12-20. The builds and settings changed between runs, so they aren't success rates for one build.

**Outgoing, 17 dials the modem accepted:**

| Result | Calls |
| --- | --- |
| Ended before ringing, cause 128 where it was logged (4 of the 5) | 5 |
| Answered, then ended right away (two with SIP 408) | 3 |
| Answered, held about 20 s, then ended | 2 |
| Answered, held about 34 to 36 s, then ended by itself | 2 |
| Rang, but the 8 Pro never saw it as active, so I or the script hung up | 2 |
| Held until I or the script hung up (about 12, 16 and 120 s) | 3 |

**Incoming, 7 tries:**

| Result | Calls |
| --- | --- |
| Caller got "not available", nothing reached the 8 Pro | 3 |
| Rang and answered | 2 |
| Rang, but the modem refused the answer | 1 |
| Rang, but the caller got "busy" and the 8 Pro stayed on the incoming screen | 1 |

I left out one more boot where I don't know if a call was made.

What I know about the causes:

- **Late messages.** With the link pinned, messages from the modem can wait while it sleeps. Often they only arrive after the phone sends something. The three calls that ended with SIP 408 had the longest waits (5, 12 and 18 s); one of those is the call I hung up myself. Calls that connected had up to 5 s, so the wait alone doesn't explain it.
- **A workaround.** My build can poke the modem once a second (`link_kick_interval = 1`). Both answered incoming calls had it on, and so did the "busy" one. Those runs also told the modem that the screen was on, so I don't know if either of the two helped. The first ring ever came without it. I haven't tried it on an outgoing call.
- **Cause 128.** Unknown. It isn't simply how long after registration I dial: 64 s failed, 203 s rang, 293 s failed.
- **Calls that end after 20 to 36 s.** Unknown. The two shorter ones had no mic audio going out, the two longer ones did.

**Hearing the other side.** On the first answered incoming call the output was set to none. On the second the heat guard refused the speaker, and that build then skipped the mic too. The fix for that hasn't been in a call yet. The earpiece makes no sound on husky ([#1478](https://github.com/omamobile/omamobile/pull/1478) is a draft for it, not tested by ear).

**Heat.** With the modem up the SoC sat around 59 to 63 °C, with short peaks of 66 °C during a dial and 69 °C some minutes after one. So the 60 °C stop below will end many runs early, that's expected.

## Never tried

- 5G. The runs that worked were on LTE, some with carrier aggregation.
- 2G calls. On LTE the modem reports no circuit-switched registration. I haven't forced it to 2G. It once fell back to EDGE by itself after the network refused the LTE attach.
- 3G.
- eSIM, two SIMs, and choosing the network type.
- Emergency calls.
- Sleep with the modem up, and starting it at boot.
- Which voice codec a call uses, noise suppression, and MMS.

## Hazards

- **The phone can reset itself.** On 12-19, in the only run with a SIM and without `pin_link`, the whole phone reset about 31 s after the RIL started. The link had come up 58 times in 67 s. The cause isn't proven. It hasn't happened in the pinned runs.
- **`pin_link` is a workaround.** It skips part of the normal sleep and wake exchange with the modem, and the late messages above were seen with it on. The real fix belongs in the kernel. [Kernel #425](https://github.com/omamobile/linux-omamobile/pull/425) changes the reset order at each wake and may help. I built it for husky but never loaded it.
- **Never write to `efs`, `efs_backup`, `modem_userdata`, `persist`, `modem_a` or `modem_b`.** They hold this phone's own calibration and identity. Reading them for a backup is fine.
- **Never `modprobe cpif` or `shm_ipc` by hand** to see what happens. Go through a written step with a way back.
- **Don't reboot with the modem running or its power lines high.** Stop it first and check that it stopped.
- **Slot B's tries.** An unexpected reset can use one up. At 0 the bootloader starts Android on slot A, and that wipes `userdata`.
- **Logs.** My test builds log more than they should. Numbers and SIM IDs can be in them, so don't post raw logs.
- **A hang-up the modem doesn't confirm** switches the radio off until a reboot. That happened once.

## How to test safely

This page covers my phone only, it isn't a go-ahead for other phones. Please ask @derekross before you start any modem steps on yours.

The charge and SoC limits here are stricter than the ones in MODEM-PLAN.md. Its battery temperature limits hold too: under 40 °C at the start, stop above 45 °C.

Before:

1. Make a fresh backup of the modem partitions with `tools/nv-backup -d husky DIR`, and compare against it with `tools/nv-backup -d husky --check DIR`. Any difference in the partitions above means stop.
2. Have at least 2 tries left on slot B, and know how to flash back a set that boots.
3. Be at the phone with the USB cable in. Battery 70 % or more, SoC 55 °C or less (mine idles at 53 to 55 °C on the cable, so let it cool with the screen off).
4. Turn the SIM's PIN off in another phone first.
5. Start from a fresh boot. One modem start per boot.

During:

1. Go in this order and stop at the first surprise: modem online without a SIM, then registration, data, texts, calls.
2. Call only your own second line. Never test with an emergency number.
3. Keep the phone flat on the desk, not at your ear. The call volume isn't settled.
4. Stop when it stays above 60 °C. The speaker is refused above that too.
5. One unexpected reset ends the modem tests for the day.

After:

1. Stop the modem, and reboot only when it's really down.
2. Run `tools/nv-backup -d husky --check DIR` again. In my runs the partitions still matched at the checks I logged.
3. If the kernel hangs, hold Power and Volume Up for 15 to 30 s.

## Which PR carries what

State on 2026-12-25, 20:14 UTC.

| Part | Where | State |
| --- | --- | --- |
| CPIF, the modem link driver and PHY (from the Pixel 9a) | [kernel #187](https://github.com/omamobile/linux-omamobile/pull/187) | merged |
| husky's `pcie_0`, PHY, modem and CPIF nodes | no PR, see [#1271](https://github.com/omamobile/omamobile/issues/1271) | only on my kernel |
| `pin_link` and the extra logging | no PR | test only, not for merge |
| Reset order at link wake | [kernel #425](https://github.com/omamobile/linux-omamobile/pull/425) | open, changes requested, not run on husky |
| AoC and speaker amps, needed for call audio | [kernel #313](https://github.com/omamobile/linux-omamobile/pull/313), on top of [#193](https://github.com/omamobile/linux-omamobile/pull/193) and [#324](https://github.com/omamobile/linux-omamobile/pull/324) | all open, changes requested on #313 and #324 |
| husky call audio, the one second poke, the screen-on message, no internet connection during a call | no PR | only in my build |
| A text refused over IMS goes the other route | [#1530](https://github.com/omamobile/omamobile/pull/1530), same idea as mine but not the code I ran | open, changes requested |
| Earpiece | [#1478](https://github.com/omamobile/omamobile/pull/1478) | draft |
| eSIM tool | [#1312](https://github.com/omamobile/omamobile/pull/1312) | merged, not run on husky |
| eSIM with an empty tray | [#1207](https://github.com/omamobile/omamobile/pull/1207) | open, changes requested |
| eSIM page | [#1428](https://github.com/omamobile/omamobile/pull/1428), [#1429](https://github.com/omamobile/omamobile/pull/1429) | drafts |
| 5G (NSA) | [#1190](https://github.com/omamobile/omamobile/pull/1190) | open, changes requested |

I also have fixes open for the shared modem packages. I tested them in a container only, not on a phone:

| Fix | PR | State |
| --- | --- | --- |
| A call its app gave up on isn't placed later | [#1619](https://github.com/omamobile/omamobile/pull/1619) | open |
| A refused text acknowledgement doesn't end the service | [#1620](https://github.com/omamobile/omamobile/pull/1620) | open |
| Ending one of two calls doesn't cut the other | [#1621](https://github.com/omamobile/omamobile/pull/1621) | open |
| Carrier aggregation counts as LTE at start-up | [#1622](https://github.com/omamobile/omamobile/pull/1622) | open |
| Mobile data switched off stays off | [#1623](https://github.com/omamobile/omamobile/pull/1623) | open |
| No endless probing when nothing answers | [#1627](https://github.com/omamobile/omamobile/pull/1627) | open |
| A text delivered twice shows once | [#1631](https://github.com/omamobile/omamobile/pull/1631) | open |
| A held modem's message asks for a reboot | [#1641](https://github.com/omamobile/omamobile/pull/1641) | open |

## Next

1. Five answered calls with the one second poke on, and none ending with SIP 408.
2. A call where I hear the other side.
3. The link without `pin_link`, with kernel #425.

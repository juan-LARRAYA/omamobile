# Screen casting plan

Status: 2026-12-17. Plan only, nothing here is merged. Asked for in [#1373](https://github.com/omamobile/omamobile/issues/1373) before any casting PR. What has been seen on the Pixel 8 Pro is listed under [Verified on the 8 Pro so far](#verified-on-the-8-pro-so-far), marked tested or untested; everything else is a plan. Where the package goes is the maintainer's call and is still open.

## Goal

Show the phone's screen on a TV from the phone itself, the way Android's "Cast screen" does.

- **First: Chromecast** (Google Cast receivers, e.g. an Android TV box). It goes over the normal Wi-Fi network and needs no driver changes. This is what worked in #1373.
- **Later: Miracast** (Wi-Fi Direct / WFD, built into many TVs). It needs brcmfmac P2P on the 8 Pro, which needs kernel patches. It comes after Chromecast and doesn't block it.

Both use the same sender app and the same picker. The firewall rules and how much the encoder profile helps differ between the two (see below).

## The pieces

| Piece | What | State |
|---|---|---|
| Sender | GNOME Network Displays (GND) 0.99.0, built for aarch64 (AUR recipe + `arch=('aarch64')`, + `gst-libav` for AAC). Deps all come from the Arch Linux ARM repos (gst-plugins-bad, gst-rtsp-server, gst-plugin-pipewire, ...), 20 packages in total on a set-up phone; the full list with versions goes in the package PR. It is the AUR recipe plus two patches of ours (encoder profile, firewall calls), so it's a small fork we'd have to keep up. | Built, cast once (tested) |
| Encoder settings | GND has no encoder options: the Chromecast path is fixed at 1080p30 with x264 and no bitrate set. A small patch reads a profile (low / medium / high) from `~/.config/omamobile/cast.conf` on each cast. | Built and reviewed, not run on the phone (untested) |
| Settings row | Display > "Screen cast quality" (Low / Medium / High) in omamobile-settings writes `cast.conf`. | Built, installed on my phone, not used for a cast yet (untested) |
| Screen picker | xdg-desktop-portal-hyprland (xdph) calls `custom_picker_binary`. Omarchy's `hyprland-preview-share-picker` only shows "Select region" on the phone, and a tap selects nothing. Needs a phone picker that asks (see below). | Test picker without a prompt (tested), asking picker not written |
| Firewall | ufw is on. The Chromecast receiver pulls the stream over HTTP from the phone, on a random port. | Per-IP rule by hand (tested), automatic rule not written |
| Wi-Fi Direct (Miracast only) | brcmfmac P2P patches in linux-omamobile, wpa_supplicant with P2P + WFD (Arch's build has `CONFIG_P2P=y` and `CONFIG_WIFI_DISPLAY=y`), NetworkManager's wifi-p2p device. iwd is not used for this: GND goes through NetworkManager's Wi-Fi P2P support, and NetworkManager uses wpa_supplicant for that. | Discovery tested with the patches, no Miracast cast yet |

## How each of the maintainer's asks is met

### The picker asks on each request and names the app

- A new `omamobile-share-picker`, set as xdph's `custom_picker_binary`. It offers the whole screen only (no windows, no regions).
- On every call it shows a yes/no sheet: "<App name> wants to share your screen" with Share / Don't share. Share prints `[SELECTION]/screen:<output>`. Don't share, closing the sheet, or a timeout prints nothing and exits non-zero, so xdph cancels.
- The app's name: xdph 1.5.0 doesn't pass it. `CScreencopyPortal::onSelectSources` gets the `appID` but only logs it (`src/portals/Screencopy.cpp` line 86), then calls `promptForScreencopySelection()` with no arguments (line 260). That function (`src/shared/ScreencopyShared.cpp` lines 241-267) gives the picker at most `--allow-token` (only when `allow_token_by_default` is on) and the `XDPH_*_SHARING_LIST` environment variables. So the name needs another way (the portal request, or a small xdph patch that passes the app ID), and I'll come back to you with that before the picker PR goes in, since the name is part of your ask. I won't ship a nameless prompt without asking you first.
- The sheet times out after 30 s (Don't share), and isn't shown over the lock screen: a request while locked is refused. Whether xdph cancels cleanly when the picker prints nothing is untested.
- A yes is for that one request only. Omarchy's `xdph.conf` sets `allow_token_by_default = true`, which lets an app reuse a grant without asking again, and xdph also passes `--allow-token` to the picker, so whether a token is kept may depend on what the picker prints too. The plan is to turn the setting off and have the picker never grant a token; that every request then asks is untested, and so is what happens to tokens already saved on set-up phones. The xdph source already shows a valid saved token skips the picker entirely (`src/portals/Screencopy.cpp` lines 219-220, "restore data valid, not prompting"), so tokens saved on set-up phones have to be dealt with in the migration; the rest gets checked on the phone.
- The draft I had before (always answers the screen, no prompt) won't be sent.

### The firewall opens only while casting, only to the receiver

- A small root helper, `omamobile-cast-firewall open <receiver-ip> <port>` / `close`, run through polkit for the logged-in user. The polkit rule allows it with no prompt for the user's active local session only (`allow_active` yes, `allow_inactive` and `allow_any` no), so a cast doesn't ask for the PIN every time. It adds one ufw rule: TCP from that one receiver address, to the one port GND's HTTP server bound, in on the Wi-Fi interface. Nothing else, and it's tagged with a comment so `close` removes exactly that rule.
- The helper checks its arguments itself and never passes them raw to ufw: one unicast IPv4 or IPv6 address on the current Wi-Fi subnet (no CIDR, no `any`, no hostname), one port, one rule at a time (a new `open` replaces the old one). It also refuses a port that no process of the calling user is listening on (the listening socket's owner checked against the caller's uid). That doesn't stop another app of the same user from opening a port GND holds, but it can't open a port nothing of the user's is listening on.
- GND (our patch) calls `open` once it knows the receiver and port, and `close` when the stream ends or fails. For crashes: the helper watches the calling process and closes when it exits, and the rule also has a lease (dropped if GND doesn't renew it). It also closes on Wi-Fi disconnect or a network change, and at boot and logout.
- Limits I can't remove: any app running as the user could call the helper too (polkit can't prove the caller is GND), though it only gets one port to one LAN address. Receivers are found by unauthenticated mDNS, so a device on the LAN can pretend to be a receiver, and a source-address rule doesn't stop someone on the LAN who takes that address.
- No rule for the whole network, no rule between casts.
- Miracast needs more than one rule: RTSP 7236/tcp from the TV, and DHCP 67/udp if the phone is the group owner (before DHCP the TV has no address yet, so that one can only be scoped to the group interface). The rest gets the TV's address once it has one. Same open/close and cleanup, while the group is up. Exact ports get settled in the Miracast PR.

### The brcmfmac P2P patches go in their own linux-omamobile PR, and the 7 Pro stays as it is

- The patches from #1373 (fallback when the firmware sends no interface event for the P2P device; P2P scan request built with the same versioned scan layout as normal scans) go to linux-omamobile as one PR, with nothing else in it.
- The 7 Pro (BCM4389) uses the same driver. The PR will show:
  - which code paths the changes reach on BCM4389. The fallback runs when the IF event never arrives, and the 7 Pro reaches that path too: an old 7 Pro log shows that same timeout (see [linux-omamobile#435](https://github.com/omamobile/linux-omamobile/pull/435)), so the fallback isn't a no-op there. The scan change should only matter for firmware that reports a newer scan version, but that is to be shown, not known yet (I don't know which scan version the 4389 firmware reports);
  - a before/after run on a 7 Pro: Wi-Fi connects, scans, survives suspend and resume, P2P device creation and P2P find behave the same as before, and `dmesg` has no new brcmfmac errors;
  - if anything reaches BCM4389 that I can't test, it gets gated to BCM4398 and the PR says so.
- I don't have a 7 Pro, so the 7 Pro run needs someone who has one (open question 4). The kernel PR stays a draft until that run is in.

## Migration for phones already set up

`xdph.conf` comes from Omarchy and is copied to `~/.config/hypr` at setup. New installs get the same step at first login. The picker and the step ship in the same package, so the config never names a picker that isn't installed. A once-only step in `omamobile-setup-user` (omamobile-shell):

- replaces `custom_picker_binary = hyprland-preview-share-picker` with `omamobile-share-picker`, and changes an `allow_token_by_default = true` line to false (or adds the line if it's missing);
- only touches a regular file that still has Omarchy's picker line. Someone's own picker or a symlink is left alone, including their token setting;
- tries again at the next login if the file is missing or the write fails;
- should take effect at the next login, when xdph starts again and reads the file (untested).

## Default encoder settings (heat)

The video is encoded in software (x264enc), which is likely the main heat source, though I haven't measured it apart from the screen, Wi-Fi and capture. With GND's defaults (1080p30) the SoC went from 55 °C to a 58.9 °C average and 61 °C peak in about 50 s, and my test guard (60 °C three readings in a row) stopped the cast.

First guesses, to be measured, not settled numbers:

| Profile | Size | fps | Bitrate (x264, CBR) |
|---|---|---|---|
| Low (default) | 854x480 | 15 | 1000 kbit/s |
| Medium | 1280x720 | 24 | 2500 kbit/s |
| High | 1920x1080 | 30 | 4000 kbit/s |

If `cast.conf` is missing or invalid, Low applies. The shipped cast has no heat stop of its own; the guard in the test plan is a test harness only. On the Miracast path the TV picks the resolution, so the profile only caps the bitrate there (less heat relief).

## Order of PRs

1. **Phone share picker that asks**, plus the `xdph.conf` migration (both in omamobile-shell). Useful on its own for any screen sharing app.
2. **Cast firewall helper** (open/close per receiver, cleanup at boot and logout).
3. **GND package** with the profile patch and the firewall calls, wherever the maintainer wants it.
4. **Settings row** for cast quality.
5. **brcmfmac P2P** in linux-omamobile, its own PR with the 7 Pro check.
6. **Miracast**: firewall rules for the P2P group and a full cast test. Only after 5 is merged.

1-4 give Chromecast casting. 5-6 can wait.

## Test plan

On the 8 Pro, for each PR:

- **Picker:** a cast asks, with the app's name; Don't share, closing the sheet and the timeout all cancel; a second cast asks again; a phone set up before the change gets the new line after one login, and a custom picker is left alone.
- **Firewall:** `ufw status numbered` before, during and after a cast. During: one rule, one port, only from the receiver. After a normal stop, a `kill -9` of GND, a Wi-Fi disconnect and a reboot: no cast rule left. The helper refuses a subnet, `any` and a hostname.
- **Heat:** a baseline first (screen on, same brightness, no cast), then one cast per profile to the Android TV box, with the same guard as before (stop on 60 °C three readings in a row, or 65 °C once), screen brightness fixed, starting at or under 55 °C. Record average and peak, and whether the picture is watchable.
- **Audio:** check whether sound reaches the TV (GND logged a PulseAudio sink error in the first test).
- **Miracast (after the kernel PR):** P2P find, connect to a Miracast TV, cast with the Low profile, disconnect; the P2P group and its firewall rules are gone afterwards.

On the 7 Pro, for the kernel PR: stock kernel vs the patched one, Wi-Fi connect, scan, suspend/resume, P2P device creation and P2P find, `dmesg | grep brcmf` compared. Done by a 7 Pro owner.

## Verified on the 8 Pro so far

- **Tested:** GND 0.99.0 aarch64 build installs (20 packages) and finds the Android TV box over normal Wi-Fi.
- **Tested:** a cast to that box over Chromecast showed the phone screen on the TV for under a minute, stock Wi-Fi driver. It buffered a couple of times.
- **Tested:** the receiver's HTTP pulls are dropped by ufw without a rule; a TCP rule for the box's address only fixed it (removed afterwards).
- **Tested:** Omarchy's picker doesn't work on the phone; a picker that prints the screen selection gets GND straight to the receiver list.
- **Tested:** heat at GND defaults (numbers above).
- **Tested:** with the two brcmfmac patches loaded, the P2P device gets created and P2P discovery finds nearby TVs (before the scan patch, the firmware rejected every P2P scan with BCME_VERSION).
- **Untested:** whether those TVs take a Miracast stream; no Miracast cast done.
- **Untested:** P2P group (GO/client) creation, and running the station link and a P2P group at the same time.
- **Untested:** the encoder profile patch and the Settings row in an actual cast; the heat at Low.
- **Untested:** audio.
- **Untested:** an asking picker, the firewall helper and the migration (not written yet).
- **Untested:** anything on the 7 Pro.

## Open questions

1. ~~Does xdph 1.5.0 pass the requesting app's ID to `custom_picker_binary`?~~ No (`src/portals/Screencopy.cpp` lines 86 and 260, `src/shared/ScreencopyShared.cpp` lines 241-267). Still open: where the sheet gets the name from instead.
2. Where the GND package goes (our repo or elsewhere). The maintainer's call.
3. GND's Chromecast HTTP server uses a random port, so our patch has to hand the bound port to the helper. ~~Is that port known before the receiver connects?~~ Yes. `cc_ctrl_app_init` starts the server (`src/cc/cc-ctrl.c` line 297), which binds port 0 and reads the real port back (`src/cc/cc-http-server.c` lines 222-234), before it sends the LOAD with that port to the receiver (`cc-ctrl.c` lines 216-235 and 300). So the patch can call `open` between lines 297 and 300.
4. Who can run the 7 Pro check on the kernel PR?
5. Is Low cool enough to cast for minutes, not seconds? Unknown until measured.
6. Do the P2P patches also need the fork-only BCM4398 commits to apply upstream? For linux-omamobile they apply as is; upstream is a separate question.

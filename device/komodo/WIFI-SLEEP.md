<!-- SPDX-License-Identifier: MIT -->
# Pixel 9 Pro XL Wi-Fi across system suspend

On a Komodo development build, a low-battery suspend entered s2idle while
brcmfmac was aborting a scan. The device acknowledged D3. The driver took
its hot resume path and timed out on the first query two seconds later.
The interface still existed. The log after that resume contains 63 query
timeouts and 2,264 failures to reserve space on the common ring. Of the
brcmf_cfg80211_scan errors, the first 10 returned -5 and the next 1,032
returned -12. This single incident leaves the cause of the stall open.

[komodo-wifi-sleep](bringup/komodo-wifi-sleep) is an opt-in workaround.
Before systemd suspend it detaches the dedicated Wi-Fi PCIe host. After
resume or a failed suspend it binds that host again. NetworkManager can
then reprobe the radio and reconnect. This loses Wi-Fi connections and
wake over Wi-Fi during sleep. It can interrupt Wi-Fi calls and move data
to cellular. The modem PCIe host is separate.

The hook requires the Komodo device tree, the specific host and driver,
one Broadcom 14e4:4438 wireless endpoint and an unblocked radio. It skips
an already detached host. When it stands aside, `check` and the pre hook
print `Komodo Wi-Fi host skipped:` with the reason, so the journal shows
why a sleep kept Wi-Fi attached. A directory under /run records the pending
restore. The post hook only acts on a pending restore. It does not wait
for association while user sessions are frozen. No package installs it.
Direct writes to the kernel's sleep interface bypass systemd hooks.

## Runbook for a development phone

Run the [fixture tests](bringup/test-wifi-sleep.py) on a computer with
`python3 -B device/komodo/bringup/test-wifi-sleep.py -v`. Stage the hook
as /run/komodo-wifi-sleep, owned by root and executable, on a development
phone that already has working Wi-Fi. Run the following as root.

1. **Read only.** Run `/run/komodo-wifi-sleep check`. Expect
   `Komodo Wi-Fi host eligible`. Stop for any other result, an existing
   hook for this radio, a pending restore or a missing independent console.
2. **Radio interruption.** Before the unbind, start the kernel log stream
   to the laptop in a second terminal and keep it running to the end of
   this step:

   ```sh
   tools/phone-ssh dmesg -w | tee logs/komodo-wifi-sleep-kmsg.log
   ```

   On USB with a local recovery path, no active transfers and the screen
   locked, run the pair below. The timer is a fallback if the shell is
   interrupted. Require both messages, an absent pending directory, a new
   scan and HTTPS over the Wi-Fi interface. Check the kernel log for
   command timeouts and scan errors, and confirm that storage stayed
   quiet while PCIe1 went down and came back: `dmesg | grep ufshcd`
   should show no new lines. Stop on a failed check. Leave the
   timer in place on failure. Once every check has passed, stop it, so it
   doesn't run the post hook again 45 s in.

   ```sh
   h=/run/komodo-wifi-sleep
   systemd-run --collect --unit=komodo-wifi-recover --on-active=45s "$h" post suspend &&
     "$h" pre suspend && "$h" post suspend
   # After reconnection, use the interface reported by NetworkManager.
   nmcli -g SIGNAL device wifi list ifname wlp1s0 --rescan yes | wc -l
   curl -4 --interface wlp1s0 --max-time 10 -sS -o /dev/null -w '%{http_code}\n' https://example.org/
   dmesg | grep ufshcd
   # Only after every check above passed:
   systemctl stop komodo-wifi-recover.timer
   ```

3. **System suspend, higher risk.** Only on a build already qualified for
   s2idle, with an independent wake source, on the charger and with the
   modem not started. The modem's sleep inhibitor stops the run while it
   is up, and on this SoC a sleep with the modem up has left it
   unreachable until a reboot. Keep sleep inhibitors in force. Stop if the destination exists. Install
   with `install -m755 /run/komodo-wifi-sleep /usr/lib/systemd/system-sleep/komodo-wifi-sleep`.
   Run `systemd-inhibit --list --mode=block` and stop if anything holds a
   `sleep` block. Then request one `systemctl suspend`. Don't use
   `--check-inhibitors=yes`: logind refuses it whenever the owner's
   session is logged in, so on a phone in use it never suspends. Verify a real suspend and resume in the journal, both
   hook messages and the checks in step 2, including the UFS check, and
   working USB and display.
   Never discharge to the critical threshold for this test. Finish by
   removing the installed hook with
   `rm /usr/lib/systemd/system-sleep/komodo-wifi-sleep`, so a later
   low-battery sleep doesn't run it, and reboot.

**Rollback.** While awake, run `/run/komodo-wifi-sleep post suspend` to
finish any pending restore. If binding fails, keep the marker and inspect
the driver log from the independent console. Once the host is restored,
remove only the hook installed in step 3. No boot changes are needed.

## Results on 2026-12-16

On Linux `7.3.0-rc6-omamobile-komodo+`, steps 1 and 2 passed on a
development phone with NetworkManager. A fresh scan returned 32 access
points and an HTTPS request bound to Wi-Fi returned 200. USB remained
configured and the modem was online. There were station teardown errors
and a P2P interface timeout also seen at boot. The modem sleep inhibitor
refused step 3 before kernel entry. Actual system resume with this hook
and repeated cycles are unverified.

## Results on 2026-12-17

Step 3 passed on `7.3.0-rc6-omamobile-komodo+` (local build), attended,
on the charger, with the modem not started. The installed hook was the
one at 0f03f433, before the skip messages, whose eligible path is the
same, and `check` printed eligible. Three 60 s s2idle
sleeps woke on the RTC alarm, and `suspend_stats` counted three more
successes and no failures. Each sleep logged one detach and one restore
and left no pending directory. NetworkManager reconnected about 1 s after
each wake, a fresh scan listed 28 to 29 access points and HTTPS over
Wi-Fi returned 200 every time. UFS stayed at HS-G4 x2 with no new errors.
After each re-attach brcmfmac logged the lines it also logs at boot (the
P2P interface timeout, a failed scan abort and unexpected monitor
packets), with no query timeouts or ring failures. The P2P interface
does not come back after a re-attach; station Wi-Fi works. A baseline
with Wi-Fi off and no hook also woke three times out of three. What
started the original low-battery sleep, and a sleep with the modem up,
remain untested.

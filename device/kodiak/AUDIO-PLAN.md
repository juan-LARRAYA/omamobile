<!-- SPDX-License-Identifier: MIT -->
# Audio and haptics plan: AoC DSP, da21000.i3c amps, cs40l27b haptics, PipeWire, and HFP SCO (kodiak / malibu)

Status (2026-12-05): **Read-only Stock D1 I3C (`15-0048`/`15-0049` `tas25xx` + `15-0034` `aw88083`), haptics (`cs40l27b@43`), Bluetooth (`hci0`), rescue ALSA (`0` cards in `/proc/asound/cards`), and PipeWire `1.6.11` runtime facts hardware-verified; mainline Tier 5/6 audio, haptics, and AoC bindings + disabled DTS nodes compiled and schema-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue on Slot B (`ro=1`), `da21000.i3c-master` (`dw-i3c-master`) hosts bound `ti,tas25xx` amps (`15-0048` and `15-0049`, `/dev/tas_audio_dev`) alongside unbound `awinic,aw882xx_smartpa` (`15-0034`, `aw88083@34`), while `3a1cd000.i2c` hosts `cirrus,cs40l27b` (`8-0043` -> `/dev/input/event2` `cs40l26_input`). `/proc/asound/cards` is empty (`0` cards) because the AoC ALSA card is unbound in rescue, while `/run/omarchy-root` runs PipeWire `1.6.11` with `effect_input.omamobile_speaker_loudness`. Offline on `linux-omamobile` local staging branches (not yet published on GitHub: `malibu-tier5-peripherals` and `malibu-tier6-soc-complete`), `dw-i3c-master.o`, `aw88081.o`, `tas2781-i2c.o`, `cs40l26-vibra.o`, reconciled YAML bindings, and disabled DTS nodes passed `ARCH=arm64 LLVM=1 W=1`, `dt_binding_check`, `CHECK_DTBS=y W=1`, and `checkpatch.pl --strict --no-tree` (`0` code warnings/errors; pending human DCO `Signed-off-by:`).

Goal, in order of value:

1. **Haptics (`cs40l27b@43` on `3a1cd000.i2c`)**: independent of AoC and already matched in local staging branch `malibu-tier6-soc-complete` (`cs40l26-vibra.c` `cirrus,cs40l27b`).
2. **Bluetooth A2DP & HFP SCO planning (`hci0` on `da24000.uart`)**: A2DP over HCI ACL works without AoC once Bluetooth is up; HFP/HSP SCO routing must choose between AoC BT PCM or HCI transport.
3. **Speaker amplifiers on `da21000.i3c` (`tas25xx` `@48`/`@49` + `aw88083` `@34`)**: read-only ID/probing and I3C binding before AoC audio.
4. **AoC DSP (`google,aoc`) + Trusty bring-up -> ALSA sound card -> PipeWire `1.6.11` filter-chain/speaker-EQ and capture-mute guard**.

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue measurements (`kodiak` Slot B, UFS `ro=1`)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`device/kodiak/NOTES.md`)
- `L/` = `linux-omamobile` local staging branches (`malibu-tier5-peripherals`, `malibu-tier6-soc-complete` — not yet published on GitHub)

---

## 1. Facts with evidence

### 1.1 AoC DSP and Trusty dependency (`D1/`, `B1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| AoC DT & module state in rescue | `google,aoc` present in Stock DT; `aoc_core` module loaded (`lsmod`); `da9188-rtc` (`rtc0`) and `cpm_irq` present; `aoc_alsa_dev` remains excluded in tethered rescue | `B1/NOTES.md`, `D1/BRINGUP-NOTES.md`, `D1/live sysfs` [V] |
| Trusty state in rescue | Live DT `/trusty` (`compatible = "android,trusty-smc-v1"`, `8` child nodes); `trusty:virtio` unbound (`-ENOENT`) in rescue | `D1/live DT`, `D1/dmesg` [V] |
| Rescue ALSA sound card state | `/proc/asound/cards` and `aplay -l` show `0` sound cards (`aoc_alsa_dev` excluded in rescue, no AoC ALSA card registered yet) | `D1/procfs` (`/proc/asound/cards`) [V] |
| Mainline AoC staging | `google,malibu-aoc.yaml` + disabled `aoc@a800000` + disabled `trusty` in `malibu.dtsi`; schema and DTB clean | `L/malibu-tier6-soc-complete` (local staging branch) [V] |

### 1.2 `da21000.i3c` smart amplifiers (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| I3C master controller | `/sys/devices/platform/da21000.i3c-master` (`compatible = "snps,dw-i3c-master-1.00a"`, driver `dw-i3c-master`, `status = "ok"` -> `i3c-10` / `i2c-15`) | `D1/live DT`, `D1/live sysfs` [V] |
| Top speaker amp (`15-0048`) | `tas25xx@48`, `compatible = "ti,tas25xx"`, `status = "ok"`, bound to `tas25xx` (`revid 0x30` in `BRINGUP-NOTES.md`) | `D1/live sysfs` (`/sys/bus/i2c/devices/15-0048`), `D1/BRINGUP-NOTES.md` [V] |
| Bottom speaker amp (`15-0049`) | `tas25xx_r@49`, `compatible = "ti,tas25xx"`, `status = "ok"`, bound to `tas25xx` (`revid 0x30` in `BRINGUP-NOTES.md`) | `D1/live sysfs` (`/sys/bus/i2c/devices/15-0049`), `D1/BRINGUP-NOTES.md` [V] |
| Co-resident Awinic amp (`15-0034`) | `aw88083@34`, `compatible = "awinic,aw882xx_smartpa"`, `status = "okay"`, unbound (`driver` symlink absent in rescue) | `D1/live DT`, `D1/live sysfs` (`/sys/bus/i2c/devices/15-0034`) [V] |
| Module & char device in rescue | `snd_soc_tas25xx` loaded, `/dev/tas_audio_dev` present, `/proc/asound/cards` empty (`0` cards while AoC ALSA is unbound) | `D1/procfs`, `D1/devfs` [V] |
| Mainline I3C amp staging | Reconciled `ti,tas25xx.yaml` and `awinic,aw882xx-smartpa.yaml` (`awinic,aw882xx_smartpa`); disabled `aw88083@34`, `tas25xx@48`, `tas25xx_r@49` in `malibu-kodiak.dts`; `dw-i3c-master.o`, `aw88081.o`, `tas2781-i2c.o` build `W=1` clean | `L/malibu-tier5-peripherals`, `L/malibu-tier6-soc-complete` (local staging branches) [V] |

### 1.3 `cs40l27b` haptics on `3a1cd000.i2c` (`D1/`, `L/`)

| What | Value | Evidence |
| --- | --- | --- |
| Live DT node (`i2c@3a1cd000`, `i2c-8`) | `cs40l27b@43` (`compatible = "cirrus,cs40l27b"`, `status = "okay"`), child `cs40l26_codec@snd` (`cs40l26-codec`) | `D1/live DT` [V] |
| Live evdev / FF device | `/dev/input/event2` (`cs40l26_input`, Product `0xa270`, Version `0x00b2`, `/devices/platform/3a1cd000.i2c/i2c-8/8-0043/input/input2`, `EV = 200001`, `FF = 124020000 0`) | `D1/live sysfs` (`/proc/bus/input/devices`) [V] |
| Mainline haptics reconciliation | `cirrus,cs40l26.yaml` (`cirrus,cs40l27b`), `cs40l26-vibra.c` OF match, disabled `cs40l27b@43` in `malibu-kodiak.dts`, compiled `W=1` clean | `L/malibu-tier6-soc-complete` (local staging branch) [V] |

### 1.4 PipeWire `1.6.11`, speaker-EQ, and Bluetooth HFP SCO (`D1/`)

| What | Value | Evidence |
| --- | --- | --- |
| PipeWire runtime in `/run/omarchy-root` | PipeWire `1.6.11` (`PulseAudio (on PipeWire 1.6.11)` `15.0.0`, `float32le 2ch 48000Hz`) + WirePlumber active; `5` nodes active (`pw-cli ls Node`, `wpctl status`) | `D1/PipeWire` (`pw-cli`, `pactl info`) [V] |
| Filter-chain / speaker-EQ drop-in | `effect_input.omamobile_speaker_loudness` active (`omamobile.speaker-eq = "package"`, `/usr/share/pipewire/pipewire.conf.d/60-omamobile-speaker-loudness.conf`); `libpipewire-module-filter-chain.so` and `libpipewire-module-loopback.so` present | `D1/PipeWire` [V] |
| Rescue source state | `pactl get-source-mute @DEFAULT_SOURCE@` returns `No such entity` (`0` ALSA devices) until an ALSA capture/AoC card binds | `D1/PipeWire` (`pactl`) [V] |
| Bluetooth `hci0` & HFP SCO | `hci0` bound via `da24000.uart/tty/ttyS1` (`BlueZ 5.88`, flags `powered ssp br/edr le secure-conn cis-central cis-peripheral iso-broadcaster sync-receiver`); A2DP runs over HCI ACL without AoC, whereas HFP SCO voice requires either AoC BT PCM routing or switching controller SCO routing to HCI transport | `D1/live sysfs`, `D1/BRINGUP-NOTES.md`, `cheetah/AUDIO-PLAN.md` [I] |

---

## 2. Design and options

1. **Bring up `cs40l27b@43` haptics first (no AoC dependency):**
   - `cs40l26-vibra.c` + `cirrus,cs40l27b` (on local staging branch `malibu-tier6-soc-complete`) runs directly on `3a1cd000.i2c` without AoC or Trusty, giving an immediate non-audio validation of `3a1cd000.i2c` and FF rumble (`FF_PERIODIC`/`FF_RUMBLE`). Note `cs40l26_codec@snd` stays disabled until AoC/ASoC TDM is active.
2. **Probe `da21000.i3c` (`tas25xx@48`/`@49` + `aw88083@34`) read-only before AoC audio:**
   - Verify `dw-i3c-master` enumerates `0x48`, `0x49`, and `0x34` cleanly and reads chip IDs without touching AoC or driving speaker protection blindly. Clarify the exact role of `aw88083@34` alongside dual `ti,tas25xx` (`@48`/`@49`) (e.g., receiver/boost/ancillary amp vs variant SKU) before binding ASoC codecs.
3. **Separate AoC ALSA bring-up from PipeWire filter-chain/speaker-EQ:**
   - Keep rescue sessions fail-closed on audio capture while `/proc/asound/cards` shows `0` cards, so PipeWire `1.6.11` and WirePlumber run cleanly without masking unbound ALSA capture (`No such entity`). Once AoC + Trusty boot `aoc_alsa`, tune `60-omamobile-speaker-loudness.conf` against measured speaker protection (`tas25xx` / `aw88083`) and factory calibration (`persist`) without ever mounting `persist` read-write.
4. **Bluetooth A2DP before HFP SCO:**
   - Verify Bluetooth A2DP over `da24000.uart` (`hci0`) first (pure HCI ACL, no AoC needed); then test controller SCO-over-HCI vs AoC BT PCM for HFP calls.

---

## 3. What was built (local staging branches on `linux-omamobile`, not yet published on GitHub)

| Local staging branch | Subject | Scope |
| --- | --- | --- |
| `malibu-tier5-peripherals` (not yet published) | Tier 5 bus, audio, and haptics bindings + disabled DTS nodes | `aoss_pg_i3c0`, `lsioe_i2c0`, `ti,tas25xx.yaml`, `cirrus,cs40l26a` (`0x43`), `ti,tas25xx` (`0x48`/`0x49`), `brcm,bcm4390-bt` |
| `malibu-tier6-soc-complete` (not yet published) | `dt-bindings: peripherals: reconcile Malibu Tier 5 audio, haptic, NFC, and modem bindings` | Reconciled `cirrus,cs40l26.yaml` (`cirrus,cs40l27b`) and `awinic,aw882xx-smartpa.yaml` (`awinic,aw882xx_smartpa`) |
| `malibu-tier6-soc-complete` (not yet published) | `input: cs40l26-vibra: match cirrus,cs40l27b compatible`; AoC binding & reconciled disabled DTS | `cs40l26-vibra.c` (`cirrus,cs40l27b`), `google,malibu-aoc.yaml`, disabled `aw88083@34`/`tas25xx@48`/`tas25xx_r@49`/`cs40l27b@43`/`aoc@a800000`/`trusty` |

Checks (local staging branch `malibu-tier6-soc-complete`, offline): `dw-i3c-master.o`, `aw88081.o`, `tas2781-i2c.o`, `cs40l26-vibra.o`, `trusty*.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` all passed with `0` code warnings/errors (pending human DCO `Signed-off-by:`).

---

## 4. Risks

- **Speaker damage without protection / calibration:** Driving `tas25xx` or `aw88083` at full gain without speaker protection DSP tuning or factory `persist` calibration risks speaker thermal/excursion damage. Start muted / -20 dBFS and respect `persist` read-only (`debugfs` or `ro=1` copy only).
- **AoC reset / SError & `rmmod` shutdown hang:** Reading AoC registers while AoC is in reset aborts the SoC (SError). As seen on `cheetah`, unloading AoC modules during bring-up can oops the deferred-probe worker and hang shutdown — reboot rather than `rmmod` if AoC probe fails.
- **Unexpected physical vibration / audio:** Announce haptics (`cs40l27b`) and speaker tests to the human holding/monitoring the phone (`AGENTS.md` §1).
- **Capture privacy & UFS `ro=1`:** Keep mic capture muted/closed until explicitly requested by the user and keep all UFS partitions `ro=1`.

---

## 5. Gated runbook

Ask the human before any flash, reboot, haptic buzz, or speaker tone (`AGENTS.md` §1). Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate A0 — Read-only I3C, haptics, AoC, PipeWire, and `ro=1` baseline (completed on D1)

- **Commands:** Read-only sysfs/procfs/PipeWire inspection (writes nothing): `ls -l /sys/bus/i2c/devices/15-00{34,48,49}/{name,modalias,driver} /dev/tas_audio_dev /sys/class/rtc/rtc0`, `cat /proc/asound/cards`, `aplay -l`, `arecord -l`, `lsmod | grep -E 'aoc|tas25xx|dw_i3c'`, `cat /proc/bus/input/devices`, `wpctl status`, `pw-cli ls Node`, `pactl get-source-mute @DEFAULT_SOURCE@`, and `cat /sys/block/sd*/ro`.
- **Expect/Pass:** `15-0048`/`15-0049` (`ti,tas25xx`) and `15-0034` (`aw88083`, unbound) present on `da21000.i3c`, `cs40l27b@43` at `event2`, `/proc/asound/cards` empty (`0` cards), PipeWire `1.6.11` exposes `effect_input.omamobile_speaker_loudness`, `ro=1` across all 108 UFS nodes.
- **Stop if:** Any UFS node is not `ro=1`, or I3C/I2C bus errors appear in `dmesg`.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate A1 — Offline compile & DT schema check (completed)

- **Commands:** Build local staging branch `malibu-tier6-soc-complete` (not yet published on GitHub) with `ARCH=arm64 LLVM=1 W=1`, `dw-i3c-master.o`, `aw88081.o`, `tas2781-i2c.o`, `cs40l26-vibra.o`, `trusty*.o`, `dt_binding_check`, and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`.
- **Expect/Pass:** `0` errors and `0` warnings; all new audio/haptics/AoC nodes stay `status = "disabled"`.
- **Stop if:** Any `W=1` warning or DT schema failure.
- **Rollback:** Fix branch commit before hardware testing.
- **Risk:** None.

### Gate A2 — `cs40l27b@43` haptics bring-up on `3a1cd000.i2c` (announce to human)

- **Commands:** RAM-boot Slot B with an overlay enabling `3a1cd000.i2c` and `cs40l27b@43` (`cs40l26_vibra` blacklisted at boot); stream `/dev/kmsg`, `modprobe cs40l26_vibra`, check `/dev/input/event*` FF capabilities, and run a brief low-amplitude FF rumble test.
- **Expect/Pass:** `cs40l26-vibra` probes `cirrus,cs40l27b` (`0x43`) without I2C timeouts, registers FF input device, and produces clean short buzz.
- **Stop if:** I2C write failure, firmware load timeout, or continuous vibration.
- **Rollback:** Reboot without overlay (`status = "disabled"`).
- **Risk:** Low-medium (physical vibration; announce first).

### Gate A3 — `da21000.i3c` (`tas25xx@48`/`@49` + `aw88083@34`) read-only ID & Bluetooth A2DP

- **Commands:** Enable `da21000.i3c` and `tas25xx`/`aw88083` nodes via overlay (codec drivers blacklisted at boot); `modprobe dw-i3c-master`, verify I3C/I2C target enumeration (`0x48`, `0x49`, `0x34`) and read chip revision IDs read-only; separately test Bluetooth `hci0` A2DP sink playback via PipeWire.
- **Expect/Pass:** `dw-i3c-master` enumerates all three targets cleanly without bus stalls; BlueZ + PipeWire play A2DP audio.
- **Stop if:** `dw-i3c` `-ECANCELED` storm, I3C bus hang, or kernel oops.
- **Rollback:** Reboot without overlay.
- **Risk:** Medium.

### Gate A4 — AoC + Trusty -> `aoc_alsa` sound card & HFP SCO routing (announce to human)

- **Commands:** Once Trusty + AoC firmware authentication/mailbox drivers are staged on mainline (`status = "disabled"` -> overlay, blacklisted at boot), stream `/dev/kmsg`, load AoC, verify `/proc/asound/cards` and `aplay -l` show at least one sound card, test a -20 dBFS speaker tone through `60-omamobile-speaker-loudness.conf` while keeping capture muted via `wpctl` / `pactl`, and test HFP SCO (HCI transport vs AoC BT PCM).
- **Expect/Pass:** AoC boots without SError, ALSA playback/capture PCMs register, `pactl get-source-mute @DEFAULT_SOURCE@` succeeds, speaker-EQ and capture-mute controls work cleanly, HFP call audio routes both ways.
- **Stop if:** AoC boot timeout, SError, speaker distortion/overcurrent, or shutdown hang (do not `rmmod` AoC; reboot cleanly).
- **Rollback:** Reboot without overlay.
- **Risk:** Medium-high.

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Read-only I3C / devfs / procfs checks (`ls -l /sys/bus/i2c/devices/15-00{34,48,49}/{name,modalias,driver}`, `cat /proc/asound/cards`, `ls -l /dev/tas_audio_dev` — writes nothing): `15-0048`/`15-0049` `ti,tas25xx` bound (`revid 0x30` in `BRINGUP-NOTES.md`), `15-0034` `aw88083` (`awinic,aw882xx_smartpa`) unbound, `/dev/tas_audio_dev` present, `/proc/asound/cards` empty (`0` cards), `aoc_core` loaded (`da9188-rtc` and `cpm_irq` present, `aoc_alsa_dev` excluded in rescue).
  - Haptics (`3a1cd000.i2c` `cs40l27b@43`): `/dev/input/event2` (`cs40l26_input`, `0xa270` v`0x00b2`, `FF=124020000 0`).
  - PipeWire `1.6.11` (`pw-cli ls Node`, `wpctl status`, `pactl info`, `pactl get-source-mute @DEFAULT_SOURCE@` — read-only checks): `effect_input.omamobile_speaker_loudness` (`60-omamobile-speaker-loudness.conf`) active; capture returns `No such entity` while `0` ALSA cards exist.
  - Bluetooth `hci0`: live via `da24000.uart/tty/ttyS1` (`BlueZ 5.88`).
- **2026-12-05 (Offline compile & schema check on local staging branch `malibu-tier6-soc-complete`, not yet published on GitHub):**
  - `dw-i3c-master.o`, `aw88081.o`, `tas2781-i2c.o`, `cs40l26-vibra.o`, `trusty*.o`, `dt_binding_check`, `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb`, and `checkpatch.pl --strict --no-tree` all passed with `0` code warnings/errors (human DCO `Signed-off-by:` pending).

### 6.2 Open questions

1. What role does `aw88083@34` (`awinic,aw882xx_smartpa`) play alongside dual `ti,tas25xx` (`15-0048`, `15-0049`) on `da21000.i3c` (e.g., earpiece/boost/ancillary amp vs board-variant node), and which `ti,tas25xx` vs `tas2781-i2c` / `aw88081` driver path binds each cleanly?
2. Which exact `persist` calibration path and `60-omamobile-speaker-loudness.conf` filter-chain tuning apply to `kodiak`'s speaker pair once `aoc_alsa` exposes PCM devices?
3. Does `kodiak`'s `hci0` (`da24000.uart` / BCM4390) support HCI-transport SCO routing cleanly under PipeWire/BlueZ, or must HFP/HSP use AoC `BT_RX`/`BT_TX` PCM?

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (author sign-off pending).

- `[V]` **AoC card on M/:** with the Trusty/GSA prerequisites (`gsa-ns`, `aurdsp`, `amb_smmu`) and the AoC mailbox controller (`google,mba-ctrl`, draft PR `omamobile/linux-omamobile#393`) booted, `google,malibu-aoc` (draft PR `#394` with `#397`; `google,aoc-snd-card.yaml` omitted there to coordinate with `#193`/`#313`/`#324`) exposes ALSA card `0` (`googleaocsndcar`, `google,aoc-snd-card`). PipeWire `1.6.x` and WirePlumber run on it with a UCM2 profile and expose speaker (`EP6`) and microphone (`EP1`) endpoints; an `S32LE` format and capture ring-pointer buffer-wrap fix (`#394`) were needed for clean capture.
- `[V]` **Playback and capture:** real speech playback to the speaker (at a quiet desk level with sink volume capped `<= 8%`) and microphone capture through the AoC DSP, plus a loopback measurement, worked on hardware. A second AoC boot after `AoC unload` is rejected with `-5` (`-EIO`) until reboot, so the AoC modules are not unloaded at runtime.
- `[V]` **UCM2 caveat:** a profile copied from `cheetah` and left in an overlay shadowed the kodiak profile and left PipeWire on a dummy output; the kodiak UCM file must win, and the sink must stay capped to a quiet volume before playback.
- `[V]` **Bluetooth voice path:** `BCM4390B1` `sco_routing` reads back `1` (HCI); see [`CONNECTIVITY-PLAN.md`](CONNECTIVITY-PLAN.md) M2. Manual A2DP playback and HFP mic capture worked on paired Bluetooth headphones; automatic headset reconnect across `s2idle` wake is `[U]`.
- `[U]` The `tas25xx` amplifier tuning and speaker EQ are not final, and multi-device `zuma`/`gs201` regressions on `#394` are untested; levels above a quiet desk volume were not tested.

### Mainline 7.3 follow-up (2026-12-13)

- `[V]` **Haptics (`cs40l27b@43`) post-wake retry on `M/`:** `cs40l26-vibra` (`omamobile/linux-omamobile#384`) verified `FF_RUMBLE` and `-EAGAIN` DEVID read retry across sleep on `kodiak` Slot B (`0` first-probe `-EAGAIN` failures).
- `[V]` **PipeWire / WirePlumber UCM2 binding on `M/`:** inside the RAM-backed Omamobile Wayland session, PipeWire and WirePlumber bind `googleaocsndcar` (`aoc-snd-card` `HiFi.conf` with `S32LE`) cleanly while keeping sink volume capped `<= 8%` and capture quieted by default.
- `[U]` `tas25xx` (`da21000.i3c`) EQ tuning, `aw88083@34`, and automatic Bluetooth headset reconnection across `s2idle` remain `[U]`.

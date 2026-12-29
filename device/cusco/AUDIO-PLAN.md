<!-- SPDX-License-Identifier: MIT -->
# Audio plan (cusco / SM6450)

Status (2026-12-25): **both speakers, the earpiece mode and both microphones work, from
RAM**, also from the desktop. The volume is capped at -30 dB on purpose.

Goal: sound, then speakers and microphones.

[V] = read from the phone or from source. [I] = inference, still to check.

## Safety: the speakers have no protection

On Android the ADSP watches the temperature and the travel of the speakers. That code is
not available here. The amplifier driver therefore refuses any volume above -30 dB and
starts with the amplifiers off. Do not raise the cap until there is a protection to
replace it.

## Facts

- [V] Two FourSemi mono amplifiers on I2C2: `0x35` drives the top speaker, which is also
  the earpiece, and `0x34` the bottom one. Their resets are GPIOs 106 and 103. The chip ID
  is `0x29`; the vendor driver only calls it FS19xx.
- [V] After its reset an amplifier takes up to 16 ms to answer.
- [V] Their settings come from the phone's own `fs19xx.fsm`, which stays off the
  repository.
- [V] The amplifiers are on the first LPASS LPI I2S port, which the ADSP knows as the
  primary interface of `LPAIF_VA`. The right channel is empty with 16 bit slots, so the
  port runs at 32 bits, as in stock.
- [V] Each amplifier has to be told its channel. Without that the bottom one was silent.
- [V] The microphones are analog, on a WCD9370: AMIC1 is at the bottom edge, AMIC3 at the
  top. AMIC3 arrives on `SWR_MIC4`.
- [V] The kernel publishes the audio services once the ADSP is ready. No user space
  service is needed.
- [I] Asking the port for 32 bits with a topology that lacks the device-side format
  converter crashed the ADSP, and USB with it. Use the topology here.

## Files

| File | Installed as |
| --- | --- |
| `audio/Motorola-cusco.m4` | `/lib/firmware/qcom/sm6450/Motorola-cusco-tplg.bin`, built as its header says |
| `audio/ucm2/Motorola/cusco/` | `/usr/share/alsa/ucm2/Motorola/cusco/`, with a link from `ucm2/conf.d/sm6450/Motorola-cusco.conf` |
| `audio/wireplumber/60-cusco-speaker-volume.conf` | `/etc/wireplumber/wireplumber.conf.d/` |

## Runbook

1. Boot from RAM a kernel without storage drivers, with the files above and `fs19xx.fsm`.
2. Start the ADSP. The card `Motorola-cusco` appears by itself.
3. Play silence first, then a tone at -12 dBFS with the amplifiers at -48 dB. Go up to
   -30 dB in steps of 6 dB and listen at each one.
4. Record both microphones while each speaker plays alone. Each speaker is loudest on the
   microphone at its own edge.
5. In the desktop, play and record at the same time and use the volume keys.

## Results

A 1 kHz tone at -30 dB, as the level each microphone recorded:

| Playing | Level |
| --- | --- |
| top speaker | 192 on the top microphone |
| bottom speaker | 148 on the bottom microphone |
| earpiece mode | 36, on the top microphone only |
| amplifiers off | noise only |

- [V] By ear, both speakers sound and are clean.
- [V] In the desktop, WirePlumber lists the speaker and the microphones, and playing and
  recording work at the same time. The volume keys change the level.

## Open questions

- Speaker protection, and with it a normal loudness.
- Not tested: wired headphones, which the device tree does not describe, calls, and sound
  after a sleep.
- `SWR bus clsh detected` was logged once by the SoundWire bus. The cause is not known.

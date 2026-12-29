<!-- SPDX-License-Identifier: MIT -->
# CPU idle and UFS power plan (cusco / SM6450)

Status (2026-12-25): **done, from RAM**: with the cable out, the idle states of the
CPUs and of the UFS lower the drain from 1532 to 909 mW.

Goal: the CPUs and the storage sleep when nothing uses them, and the drain drops.

[V] = read from the phone or from source. [I] = inference, still to check.

## Facts

- [V] The firmware is PSCI 1.1 and supports the OS-initiated mode. The stock device
  tree has two idle states per CPU and two for the whole group.
- [V] Our device tree has the CPU states and the first group state, with the stock
  latencies. The deeper group state also lowers CX; it is left out until tested.
- [V] The RPMh controller needs the power domain of the CPU group, so
  `dtbs_check` asks for it.
- [V] The UFS driver already stops its clocks after 150 ms and puts the link in
  Hibern8. Nothing had to be written for it.

## Two mistakes to avoid

- **Give the UFS its SMMU stream, `0x20`, before turning it on.** Without it, an
  image with the SMMU on hung, with USB listed but no answer. [I] The SMMU refused
  the UFS transfers. With the stream, the same kernel reads without errors.
- **L5B supplies the USB PHY and also the DSI PHY of the panel.** Describe both
  users, or the USB may turn it off under the display when it sleeps.

## Runbook

1. Take a fresh read-only copy of `persist`, `modemst1`, `modemst2`, `fsg_a`,
   `fsg_b` and `fsc`. Stock Android changed `persist` and `modemst1` each time it
   ran.
2. Boot from RAM a kernel that refuses every write, first tested in QEMU against
   an emulated UFS.
3. Read `/sys/devices/system/cpu/cpu*/cpuidle/state*/{name,usage,time}`.
4. Start the ADSP to read the battery, then take the cable out.
5. Alternate the modes for 60 s each, three rounds. Drop the first 15 s of each,
   sample once a second, and multiply voltage by current:
   - CPU states: `cpuidle/state[12]/disable`;
   - UFS: `clkgate_enable` and `auto_hibern8`.

## Results

All with the panel on, showing the console, nothing else running, and the battery at
36 C.

| CPU states | UFS sleep | Drain, rounds 1 to 3 | Mean |
| --- | --- | --- | --- |
| off | off | 1534, 1530, 1530 mW | 1532 mW |
| on | off | 1457, 1456, 1458 mW | 1457 mW |
| on | on | 909, 911, 908 mW | 909 mW |

- [V] The CPU states save 75 mW and the UFS sleep 548 mW: 41 % together.
- [V] An earlier image without UFS measured the CPU states alone: 1901 to 1852 mW,
  49 mW less. [I] The absolute values of the two images differ for a reason not
  found yet, so compare only within an image.
- [V] At rest, the CPUs spend 64 to 99 % of the time in their deepest state. With the
  desktop up and idle, 76 % on average.
- [V] The desktop, touch and USB kept working with the idle states on.

## Open questions

- [V] The group state was never entered, not even with the cable out. Why is not
  known.
- Not tested: the deeper group state, UFS with the desktop, the drain with the
  screen off, and the drain of stock Android to compare.

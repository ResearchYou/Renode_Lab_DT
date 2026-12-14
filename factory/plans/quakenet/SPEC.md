# QuakeNet: earthquake early warning for Bucharest (design spec)

Branch: `stm32f4-multi/quakenet-eew`. Image tags: `stm32f4-multi-quakenet-eew` (full) and
`...-core` (course lab). Status: spec. Depends on a sensor-and-clock spike (section 10). What
is already known: a Renode UART hub delivers bytes in about 4 us, does not emulate baud,
interleaves simultaneous senders byte by byte, and is byte-identical with
`SetGlobalSerialExecution true` (`factory/spikes/uart-bus/FINDINGS.md`). Renode 1.16.1's
`Sensors.LIS2DW12` has `FeedAccelerationSamplesFromRESD`, `SampleRate`, `Interrupt1` and
`Interrupt2` (probed on the cluster 2026-12-14; `LIS2DS12`, `ADXL372`, `LSM303DLHC` and
`MC3635` have no RESD feed, `LSM6DSO` does not exist).

## 1. Story

The Vrancea zone bends the Carpathians 150 km north-east of Bucharest. Its earthquakes start
90-150 km deep, so the first (P) waves reach the stations above the source quickly, while the
destructive shear (S) waves need about 45 s to reach Bucharest. On 4 March 1977 an M7.4 Vrancea
earthquake killed about 1,500 people there. Since then, an early-warning system can give
Bucharest 20-30 s: enough to stop trains and lifts, open fire-station doors, and get children
under desks.

A university runs a cheap backup network: six MEMS accelerometer stations in the Vrancea
hills, joined by a shared radio channel to a processing centre. The firmware was lost with a
laptop. The participant writes the station firmware (every level) and the centre firmware
(hackathon level). Tonight's test replays a synthetic M6.x deep event, chosen at random after
the firmware is built, with everything a real network sees: a truck on the road next to one
station, a station whose sensor died, a station with a cheap crystal that booted late, a
radio collision, and a lost beacon.

Time is real time: 1 virtual second is 1 second. A run lasts 72 virtual seconds.

## 2. Topology

Eight Renode machines (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`.
USART3 of every machine joins one UART hub `radio` (the shared channel). USART2 of every
machine goes to its own log file.

| Machine | Role | Firmware | Extras |
|---|---|---|---|
| n1..n6 | Stations S1..S6 | participant `station.elf` (one ELF; the role word gives the station id) | `LIS2DW12` on I2C1 at 0x19, INT1 to a GPIO input (pin chosen by the spike), fed from a per-station RESD file |
| n0 | Processing centre | participant `centre.elf` (full) or the organisers' prebuilt reference (core) | none |
| n7 | Network controller | trusted | beacon and time master, channel sniffer, civil-protection gateway |

Station geometry (flat local km: x east, y north, origin at the middle of the network; every
quantity a participant needs is in `include/quakenet.h`):

| Station | x | y | Note |
|---|---|---|---|
| S1 | -20 | 25 | |
| S2 | 15 | 30 | F3: boots 1.2 s late, crystal +180 ppm |
| S3 | 30 | -5 | F1: next to a quarry road |
| S4 | 5 | -30 | F4: its first PICK collides |
| S5 | -30 | -15 | F2: dead sensor (flat line) |
| S6 | -5 | 5 | |
| Bucharest (target) | -40 | -140 | |

## 3. Radio protocol (the participant's datasheet, copied into `include/quakenet.h`)

Frame: `0x7E | len | type | src | seq | payload | crc16`; `len` counts type..payload; CRC-16/
CCITT-FALSE (poly 0x1021, init 0xFFFF) over len..payload, high byte first. A frame is at most
24 bytes.

Air time is charged as if the channel ran at 9600 baud: 1.042 ms per byte (the channel itself
delivers bytes at once; the sniffer computes air time from the byte count, as the UART spike
recommends).

TDMA superframe of 200 ms, aligned to network time 0:

| Slot | Offset (ms) | Length | Owner |
|---|---|---|---|
| 0 | 0 | 20 | n7 beacon |
| 1..6 | 20 + 20 (k - 1) | 20 | station k |
| 7 | 140 | 40 | centre |
| guard | 180 | 20 | nobody |

A frame must start at least 2 ms after its slot starts and its air time must end at least 2 ms
before the slot ends, so a station frame carries at most 15 bytes.

| type | Name | Sender | Payload |
|---|---|---|---|
| 0x01 | BEACON | n7 | network time of the first byte (u32, us), superframe number (u16), ACK bitmap (u8: bit k = the frame of station k in the previous superframe arrived intact) |
| 0x10 | HEARTBEAT | station, every 10th superframe (2 s) | network time of the frame's first byte by the station's clock (u32, us), status (u8: bit0 sensor ok, bit1 synced, bit2 triggered), noise RMS (u16, ug) |
| 0x11 | PICK | station | P arrival, network time (u32, units of 100 us), peak acceleration in the first second after the pick (u16, ug x 10) |
| 0x12 | AMP | station (full) | the same pick time (u32), Pd: peak displacement in the 3 s after the pick (u16, um) |
| 0x20 | ALERT | centre | origin time (u32, ms), x, y (i16, 0.1 km), depth (u16, 0.1 km), magnitude (u8, x10), predicted S arrival in Bucharest (u32, ms), stations used (u8 bitmap) |
| 0x21 | CANCEL | centre | the origin time of the alert it cancels |

`seq` counts per sender; a retransmission repeats its `seq`. A station retransmits a frame
whose ACK bit is 0 in the next beacon, at most 3 times.

## 4. Ground motion and clocks (trusted)

Velocity model: homogeneous, vp = 7.2 km/s, vs = 4.1 km/s. Travel time = hypocentral distance /
velocity. Event (drawn per run after the build, see section 9): epicentre x, y uniform in
[-15, 15] km, depth uniform in [90, 140] km, origin time uniform in [18, 22] s, magnitude
uniform in [6.0, 7.0]. Example: (3, -4) km, 120 km deep, origin 20.0 s: S6 sees P at 36.8 s;
Bucharest sees S at 65.5 s.

Sensor stream per station and axis, 100 Hz in the RESD file, in g (the sensor quantises at
its full scale of +-2 g, 14-bit):
- background: 1.0 mg RMS white noise (per-station seed), a 0.2 Hz microseism of 0.5 mg, and
  1 g of gravity on Z;
- P wave from its arrival: vertical-dominant (Z : horizontal = 3 : 1), displacement
  `d(t) = Pd_true * env(t) * sum_i w_i sin(2 pi f_i t + phi_i)` with f = 1.0, 2.0, 3.0 Hz,
  envelope rising over 0.3 s; acceleration is the second derivative, computed analytically;
  `log10(Pd_true[cm]) = -3.463 + 0.729 M - 1.374 log10(R[km])` (Wu and Zhao 2006 form; R is the
  hypocentral distance), so a station that filters and integrates correctly recovers M
  within about 0.3;
- S wave from its arrival: horizontal-dominant, 4x the P acceleration, 1-4 Hz, 8 s coda;
- F1 truck at S3, 8.0-13.0 s: 12-18 Hz, 30 mg peak on every axis, emergent;
- F2 S5: exactly (0, 0, 1 g) for the whole run (a stuck sensor reads a perfect constant).

Clocks: every machine's SysTick runs fast or slow by a fixed ppm (S1 -40, S2 +180, S3 +25,
S4 -90, S5 +10, S6 -15, centre +30, n7 0), and each station boots at a fixed offset (S2 1.2 s,
others 0-0.3 s), so `k_uptime` is not network time. Network time is n7's clock. (The spike
decides the mechanism: a per-machine SysTick frequency override in the `.resc` and staggered
machine starts.)

## 5. Fault plan (fixed per image; the problem statement lists kinds, not times)

| Id | When | Where | What | Expected behaviour |
|---|---|---|---|---|
| F1 | 8.0 - 13.0 s | S3 | quarry trucks: 12-18 Hz bursts | no PICK (the 1-10 Hz band-pass removes it; a broadband STA/LTA triggers) |
| F2 | always | S5 | flat-line sensor | HEARTBEAT status bit0 = 0 within 10 s of boot; no PICK; the centre ignores S5 |
| F3 | boot | S2 | boots 1.2 s late, +180 ppm | synced (HEARTBEAT error <= 2 ms) within 2 s of its first beacon |
| F4 | first PICK of S4 | n7 | sends 6 noise bytes inside slot 4 | S4 sees ACK bit 4 = 0 and retransmits in the next superframe |
| F5 | origin + 3.0 s, 1 s | n7 | 5 beacons missing | holdover: stations keep sync within 3 ms; nobody transmits outside its slot |

## 6. What the participant builds

Provided: radio UART driver with RX timestamps (`k_cycle_get_32` at the first byte), frame
reader, `include/quakenet.h`, the band-pass and high-pass biquad coefficients (1-10 Hz,
0.075 Hz, at 100 Hz), the travel-time and Pd formulas, a 10 ms tick, `main.c` for both apps.

Station TODOs:
1. `sensor_start`: LIS2DW12 through the Zephyr sensor API at 100 Hz with the data-ready
   trigger; samples (mg, local timestamp) into a ring buffer.
2. `sync_on_beacon` and `netclock_now`: offset and drift from beacons (the first byte's
   local receive time against the beacon's network time; a PI servo or a regression over the
   last 8 beacons); holdover when beacons are missing.
3. `detect`: band-pass, STA 0.5 s / LTA 10 s on Z, trigger at ratio 4.0, re-arm below 1.5;
   pick time = trigger time minus the STA group delay (core) or the AIC minimum in the 2 s
   before the trigger (full); one PICK per event.
4. `pd_measure` (full): high-pass, integrate twice (with the high-pass after each
   integration), peak |d| in the 3 s after the pick -> AMP.
5. `health`: flat-line detection (RMS < 0.05 mg over 5 s), noise RMS for HEARTBEAT.
6. `tdma_send`: queue, slot timing by network time, frame build, retransmission on a
   missing ACK bit.

Centre TODOs (full):
7. `associate`: picks consistent with one event (pairwise |dt| <= distance / 6.0 km/s + 0.5 s).
8. `locate`: grid search x, y in [-60, 60] km at 1 km, depth 60..180 km at 5 km; origin time
   by the mean residual; RMS residual; drop the worst pick once if its residual > 0.5 s.
9. `magnitude`: per-station M from Pd and R, median.
10. `alert`: when >= 4 stations are associated, RMS < 0.3 s and M >= 5.5, send ALERT with the
    predicted S arrival in Bucharest; send one update if M changes by >= 0.3; never alert with
    fewer than 4 stations.

Native test gate (`tests/test_quakenet.c`): CRC vectors, frame round trips, biquad step
responses, STA/LTA on a synthetic step, AIC on a synthetic onset, the locator on four exact
picks, the Pd formula.

Variants: `LAB_LEVEL=core` (2-hour course lab: TODOs 1-3, 5-6 with the simple pick; the
centre is the organisers' reference; F4 and F5 off) and `LAB_LEVEL=full` (hackathon).

## 7. Checks (labkit ids, group, weight; evidence from n7's logs only)

| Id | Group | W | Pass condition |
|---|---|---|---|
| `native-tests` | build | 1 | host tests pass |
| `build` | build | 1 | both ELFs build |
| `frame-crc` | functional | 1 | no participant frame with a bad CRC or length |
| `tdma-discipline` | timing | 3 | every participant frame starts and ends inside its own slot with the guards (air time from bytes); no collision caused by a participant |
| `sync-accuracy` | timing | 3 | HEARTBEAT time vs n7's true first-byte time: within 2 ms for >= 95% of heartbeats from 2 s after a station's first beacon; within 3 ms during F5 |
| `heartbeat-rate` | functional | 1 | every station: one HEARTBEAT per 2 s +- 1 superframe |
| `pick-accuracy` | accuracy | 3 | every working station picks the P arrival within 100 ms (core) / 30 ms (full) |
| `no-false-pick` | robustness | 2 | no PICK before the first true P arrival (F1) and none from S5 |
| `sensor-health` | robustness | 1 | S5 reports bit0 = 0 within 10 s and every other station reports 1 |
| `retransmit` | robustness | 1 | F4: S4's PICK arrives intact in the next superframe |
| `pd-accuracy` | accuracy | 1 | full: AMP Pd within a factor 1.5 of the true Pd |
| `location` | accuracy | 3 | full: epicentre within 15 km, depth within 25 km, origin within 1.0 s |
| `magnitude` | accuracy | 2 | full: within 0.5 |
| `alert-latency` | safety | 3 | full: ALERT within 4.5 s after the 4th true P arrival at a working station |
| `warning-time` | safety | 3 | full: ALERT at least 18 s before the true S arrival in Bucharest; predicted S arrival within 2 s |
| `no-false-alert` | safety | 3 | no ALERT before the event, none from fewer than 4 stations, at most one update, no CANCEL |
| `channel-load` | efficiency | 1 | each station uses < 15% of its slot air time on average |

The report plots the 6 vertical traces with true and picked P and S times, the clock error of
every station over time (from heartbeats), a TDMA timeline with every frame in its slot (red
for violations), the location grid with the true and estimated epicentre, and the warning
countdown for Bucharest.

## 8. Expected numbers (to be confirmed by the generator task)

For the example event (section 4): first P at S6 36.8 s, fourth working P about 37.6 s, Pd
window ends about 40.6 s, ALERT by about 41.0 s, S in Bucharest 65.5 s: about 24 s of warning.
Over the whole event range the warning time is 20-29 s for a correct centre.

## 9. Trust and anti-cheat

- The event is drawn after the participant build from a fresh seed; the RESD files and the
  truth JSON are generated in `/tmp/run` after `build` finishes, so neither source nor build
  can read them. The report prints the seed, so any run can be replayed.
- n7 is trusted: it timestamps every frame with true virtual time and is the only graded
  evidence. The participant machines can only send frames, which n7 logs for what they are.
- The stations' clock offsets and drifts are set by the `.resc` (trusted); a station cannot
  read network time except through beacons.

## 10. Implementation tasks (DeepSeek)

1. `qn-sp` spike: LIS2DW12 + RESD + INT1 + Zephyr driver at 100 Hz on STM32F4 (sample values,
   timing, quantisation); writing RESD files from Python; per-machine clock drift and late boot
   from the `.resc`; cost and determinism of 8 machines, 7 with sensors, 72 virtual s.
2. `qn-01` generator: `quake_gen.py` (event draw, waveforms, RESD writer, truth JSON) + tests
   that recover Pd and M from the generated acceleration.
3. `qn-02` n7 firmware (beacon, faults F4/F5, sniffer log with true time, gateway), `gen_resc.py`,
   smoke run with a scripted test station.
4. `qn-03` reference station + centre passing everything; then the starters (core and full).
5. `qn-04` validator (labkit), entrypoint, Dockerfile, problem.md, hints, instructor notes.
6. `qn-05` mutation matrix (>= 12 mutations), determinism, cost; then persona sessions.

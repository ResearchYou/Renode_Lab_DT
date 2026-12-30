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

Time is real time: 1 virtual second is 1 second. A run lasts 45 virtual seconds at core level
(what is built), 72 at full level (a design).

## 2. Topology

Eight Renode machines (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`.
USART3 of every machine joins one UART hub `radio` (the shared channel). USART2 of every
machine goes to its own log file.

| Machine | Role | Firmware | Extras |
|---|---|---|---|
| n1..n6 | Stations S1..S6 | participant `station.elf` (one ELF; the role word gives the station id) | memory-mapped `QnAccel` at 0x50001000 (IRQ 62, see section 4), fed from a per-station RESD file (spike run qn-sp4-table2) |
| n0 | Processing centre | participant `centre.elf` (full) or the organisers' prebuilt reference (core) | none |
| n7 | Network controller | trusted | beacon and time master, channel sniffer, civil-protection gateway |

Station geometry (flat local km: x east, y north, origin at the middle of the network; every
quantity a participant needs is in `include/quakenet.h`):

| Station | x | y | Note |
|---|---|---|---|
| S1 | -20 | 25 | |
| S2 | 15 | 30 | F3: boots 1.2 s late |
| S3 | 30 | -5 | F1: next to a quarry road |
| S4 | 5 | -30 | F4: its first PICK collides |
| S5 | -30 | -15 | |
| S6 | -5 | 5 | F2: the sensor of S1, S2 or S6 dies during the run (flat line), drawn per run |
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

The longest station frame, the HEARTBEAT of 14 bytes, has 14.6 ms of air time. That is fixed; what the
firmware decides is the start. The first frame of a slot starts at most 5.4 ms after the slot (20 - 14.6);
the stations aim at 2 ms.

| type | Name | Sender | Payload |
|---|---|---|---|
| 0x01 | BEACON | n7 | network time of the first byte (u32, us), superframe number (u16), ACK bitmap (u8: bit k = the frame of station k in the previous superframe arrived intact) |
| 0x10 | HEARTBEAT | station, every 10th superframe (2 s) | network time of the frame's first byte by the station's clock (u32, us), status (u8: bit0 sensor ok, bit1 synced, bit2 triggered), noise RMS (u16, ug) |
| 0x11 | PICK | station | P arrival, network time (u32, units of 100 us), peak acceleration in the first second after the pick (u16, units of 0.1 mg) |
| 0x12 | AMP | station (full) | the same pick time (u32), Pd: peak displacement in the 3 s after the pick (u16, um) |
| 0x20 | ALERT | centre | origin time (u32, ms), x, y (i16, 0.1 km), depth (u16, 0.1 km), magnitude (u8, x10), predicted S arrival in Bucharest (u32, ms), stations used (u8 bitmap) |
| 0x21 | CANCEL | centre | the origin time of the alert it cancels |

`seq` counts per sender; a retransmission repeats its `seq`. A station retransmits a
PICK whose ACK bit is 0 in the next beacon, at most 3 times (4 transmissions). The bit is 1 only
if every frame of the station in that superframe arrived intact.

## 4. Ground motion and clocks (trusted)

Velocity model: homogeneous, vp = 7.2 km/s, vs = 4.1 km/s. Travel time = hypocentral distance /
velocity. Event (drawn per run after the build, see section 9): epicentre x, y uniform in
[-15, 15] km, depth uniform in [90, 140] km, origin time uniform in [18, 22] s, magnitude
uniform in [6.0, 7.0]. Example: (3, -4) km, 120 km deep, origin 20.0 s: S6 sees P at 36.8 s;
Bucharest sees S at 65.5 s.

Sensor stream per station and axis, 100 Hz in the RESD file, in g (the sensor quantises at
its full scale of +-2 g, 14-bit):
- background: white noise (per-station seed) with a floor per station, 0.60 to 1.20 mg RMS dealt out
  anew in every run, a 0.2 Hz microseism of 0.01 mg, and 1 g of gravity on Z;
- P wave from its arrival: vertical-dominant (Z : horizontal = 3 : 1), displacement
  `d(t) = Pd_true * env(t) * sum_i w_i sin(2 pi f_i t + phi_i)` with f = 1.0, 2.0, 3.0 Hz,
  envelope rising over 0.3 s; acceleration is the second derivative, computed analytically;
  `log10(Pd_true[cm]) = -3.463 + 0.729 M - 1.374 log10(R[km])` (Wu and Zhao 2006 form; R is the
  hypocentral distance), so a station that filters and integrates correctly recovers M
  within about 0.3. Level 1: w = 0.3, 0.3, 0.4 at every station. Level 2: every station's P has its
  own w, drawn per run (1 Hz 0 to 0.55, more often near the ends; 2 Hz 0 to 0.2; 3 Hz the rest), with
  the displacement scaled so that the band-passed acceleration has level 1's strength; the station's
  true Pd is `pd_true_cm * z_pd_share(p_weights)`, and um of Pd per 0.1 mg of peak go from 2.6 to 11;
- S wave from its arrival: horizontal-dominant, 4x the P acceleration, 1-4 Hz, 8 s coda;
- F1 truck at S3, 14.0-19.0 s: 12-18 Hz, 10 mg peak on every axis, emergent (after the LTA window
  has filled, or no detector would be tested by it);
- F2, S1, S2 or S6: from the drawn time on, exactly (0, 0, 1 g) (a stuck sensor reads a perfect constant).

Sensor path (spike run qn-sp4-table2): the polled I2C LIS2DW12 path is too slow under
`SetGlobalSerialExecution true` (about 47 wall s per virtual s for two sensor machines, run
cz-qn-det1), and the stock model has no FIFO. Each station therefore uses the memory-mapped
C# accelerometer `QnAccel` at 0x50001000 (`CTRL` 0x00, `X`/`Y`/`Z` 0x04/0x08/0x0C, reading Z
pops, `COUNT` 0x14, `PERIOD` 0x18), a 32-sample FIFO, a 10 ms tick and a level IRQ on NVIC
line 62 (`{ IRQ -> nvic@62 }`, firmware `IRQ_CONNECT(62, 2, ...)`). Cost: about 2.5 wall s
per virtual s for one sensor machine, 3.8 for four, 9.2 for seven plus one idle (about 11 min
for 72 virtual s; 11.8 M instructions per machine for 5 virtual s), 1.58 GiB peak. The
spike's last burst was not drained before the run ended (75 of 100 samples, 375 of 500): the
plant must drain the FIFO on the last tick so every sample is delivered.

Clocks: every machine's clock runs fast or slow by a fixed ppm (stations: drawn per run, an integer
in -550..+550, one station at least at +350 or more; centre +30, n7 0), and each station boots at a fixed offset (S2 1.2 s,
others 0-0.3 s), so `k_uptime` is not network time. Network time is n7's clock. The drift is
set on the NVIC clock as a frequency in Hz, `NOMINAL_HZ * (1 + ppm / 1e6)`: adding ppm as Hz
to 168 MHz is about 1.07 ppm, not 180 (spike review). Machine starts are staggered for the
boot offsets.

Determinism (spike run cz-qn-det1): without `emulation SetGlobalSerialExecution true` the
logs differ between identical runs (the 1 s `k_timer` jitters); with it they are
byte-identical, with or without a fixed tick. The `.resc` sets serial execution. The
`t` timestamps still differ between two identical runs of the memory-mapped path (no runs in
qn-sp4-table2 are identical), so the checks must not require exact equality of logged times:
they use fixed virtual-time tolerance windows (section 7) and the sniffer's true time, and
the determinism check compares decoded sample indices and values, not raw log bytes.

## 5. Fault plan (stations and boot offsets fixed; drifts, dead station and gap drawn per run)

| Id | When | Where | What | Expected behaviour |
|---|---|---|---|---|
| F1 | 14.0 - 19.0 s | S3 | quarry trucks: 12-18 Hz bursts | no PICK (the 1-10 Hz band-pass removes it; a broadband STA/LTA triggers) |
| F2 | from a drawn time, 12.5 to 24 s | S1, S2 or S6 (level 2: S2, S3 or S6) | the sensor dies: flat line | HEARTBEAT status bit0 = 1 until then, 0 from 7 s after; no PICK; the centre ignores the station |
| F3 | boot | S2; all | S2 boots 1.2 s late; every station's drift is drawn, up to 550 ppm | synced (HEARTBEAT error <= 2 ms) within 2 s of its first beacon |
| F4 | first PICK of S4 | n7 | sends 6 noise bytes inside slot 4 | S4 sees ACK bit 4 = 0 and retransmits in the next superframe |
| F5 | from superframe 81, 91 or 101 | n7 | 40 beacons (8 s) missing; the last is that of a heartbeat superframe | holdover: stations keep sync within 2 ms; nobody transmits outside its slot |
| F6 | every station's PICK | n7 | the ACK bit stays 0 for its first 0, 1, 2 or 3 copies (drawn per station; S4: 1 to 3, the collided copy is one; S1 of level 2 is F7's); 3: for every copy | retransmissions until the ACK, at most three, then silence |
| F9 (level 1) | from boot to about 15 s, 1.35 s of it stronger | S5 | a pump of 4-6 Hz, 22-30 mg; the ratio stays between 3.6 and 4.0 for 79 samples or more | no PICK |
| F10 (level 1) | 0.55 s, 4.9 s before S1's or S4's HEARTBEAT of 12 s | S1 or S4 | the lid: 15 mg, 4 Hz | the RMS of 500 samples, not of 400 |
| F7 (level 2) | superframes 10(c+i)-1, i = 0..3, c = 2, 3 or 4 | n7 | the beacon is cut off after 6, 1, 13 and 2 bytes | the next beacon is understood, the HEARTBEATs of the next superframe stay within 2 ms |
| F7 (level 2) | S1's PICK | n7 | its first 1, 2 or 3 copies (drawn) are not acknowledged; the beacon that answers a copy comes directly behind junk: `7E 14 3B C4 91`; its own first 6 bytes; `7E`; `7E 0A 01`, in turn | one repetition per request, in that very superframe, and none after the ACK |
| F8 (level 2) | 0.5 s from 12.5 to 18 s | S5 | a knock of 2-3 Hz, 6-15 mg x the station's gain | no PICK; the P 12 s or more later is picked |

Level 2 also puts every station on its own ground: a gain of 0.40, 0.55, 0.76, 1.05, 1.45 or 2.00, dealt
out per run, multiplies its motion and its noise (1 mg). Without it, one constant for Pd passed at every
station in 98 % of the runs.

## 6. What the participant builds

Provided: radio UART driver with RX timestamps (`k_cycle_get_32` at the first byte), frame
reader, `include/quakenet.h`, the band-pass and high-pass biquad coefficients (1-10 Hz,
0.075 Hz, at 100 Hz), the travel-time and Pd formulas, a 10 ms tick, `main.c` for both apps.

Station TODOs:
1. `sensor_start`: read `QnAccel` at 100 Hz from its level IRQ (NVIC 62), drain the FIFO
   on each interrupt, and pop the Z sample; samples (mg, local timestamp) into a ring buffer.
2. `sync_on_beacon` and `netclock_now`: offset and drift from beacons (the first byte's
   local receive time against the beacon's network time; a PI servo or a regression over the
   last 8 beacons); holdover when beacons are missing.
3. `detect`: band-pass, STA 0.5 s / LTA 10 s on Z, trigger at ratio 4.0, re-arm below 1.5;
   pick time = trigger time minus the STA group delay (core) or the AIC minimum in the 2 s
   before the trigger (full); one PICK per event.
4. `pd_measure` (level 2 and full; at 0.8 Hz, not 0.075 Hz: with this sensor's white noise the
   latter gives 10 to 1295 times the true Pd): high-pass, integrate twice (with the high-pass after each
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

Built today: level 1 (this page's core, `docker/Dockerfile`) and level 2 (`--build-arg QN_LEVEL=2`),
the station half of the full level on top of level 1's solution, see `INSTRUCTOR.md`.

Variants as first designed: `LAB_LEVEL=core` (2-hour course lab: TODOs 1-3, 5-6 with the simple pick; the
centre is the organisers' reference; F4 and F5 off) and `LAB_LEVEL=full` (hackathon).

## 7. Checks (labkit ids, group, weight; evidence from n7's logs only)

| Id | Group | W | Pass condition |
|---|---|---|---|
| `native-tests` | build | 1 | every case of the host suite right, judged outside the participant's process (`hostsuite.py`) |
| `detector-bench` | functional | 3 | the detector on eight 60 s traces from the run's seed: every pick within 100 ms of the specified detector's, none where it has none (`bench.py`, `trusted/bench/`) |
| `station-audit` | functional | 3 | the audit run only (`QN_AUDIT=1`): the station firmware on the eight 60 s bench traces, six stations with n7 in two 62 s runs (F5, F6 of the seed drawn); every pick within 100 ms of the specified detector's, none where it has none |
| `build` | build | 1 | both ELFs build |
| `trusted-inputs` | security | 1 | the grader's files are unchanged after the build and the host suite |
| `run-completes` | robustness | 1 | Renode reaches 45 s and n7 its last beacons, within three times the reference's processor time |
| `tdma-discipline` | timing | 3 | every station frame is intact, at most 14 bytes, starts in its own slot, the first one at most 5.4 ms after the slot, and the station it names sent it (`n<k>.radio`) |
| `sync-accuracy` | timing | 3 | HEARTBEAT time within 2 ms of n7's true first-byte time from 2 s after a station's first beacon, also during F5; status bit1 = 1 |
| `heartbeat-rate` | functional | 1 | every station: one HEARTBEAT per 2 s +- half a superframe, from its first beacon + 4.1 s to the end, with `seq` = superframe / 10 |
| `pick-accuracy` | functional | 3 | every working station picks the P arrival within 100 ms (core) / 30 ms (full) and sends the PICK within 2 s of it |
| `no-false-pick` | robustness | 2 | no PICK more than 100 ms before the station's P (F1), sent before the time it reports, from the dead station, or a second one |
| `sensor-health` | robustness | 1 | the station whose sensor dies reports bit0 = 1 until then and 0 from 7 s after, every other station 1; noise RMS within 20 % of the samples' |
| `retransmit` | robustness | 1 | F4: S4's PICK arrives intact in the next superframe; F6: S1's goes out 1 + 3 times; no copy after an ACK |
| `beacon-resync` | robustness | 3 | level 2: S1 sends as many copies of its PICK as the beacons behind junk ask for (F7) |
| `peak-accuracy` | functional | 1 | level 2: the PICK's peak within 20 % of the band-passed Z's in the second after the pick |
| `pd-accuracy` | functional | 3 | level 2: one AMP per working station, with the PICK's time, 2.9 to 5 s after the P; Pd within a factor 1.5 of the true vertical displacement |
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

- The event is drawn after the participant build from a fresh seed (`QN_SEED` replays one).
  Until image qn07 it was seed 1 in every run and was generated before the build, readable.
  Now `trusted/tools/grade.py` builds and runs the host suite in `labkit.sandbox` (a user of its own),
  kills what that uid left running, compares its own files with what they were, and only then
  runs `trusted/gen/draw_run.py`. The report prints the seed. A red build or host suite ends
  the run there.
- A run that uses up its processor budget is failed (`run-completes`); one that the wall clock or a
  crash ends, or that lacks one of n7's beacons, is void.
- `draw_run.py` accepts only events that the specified detector picks within 75 ms at every
  working station: of 400 raw draws, 151 (38 %) failed a correct station.
- n7 is trusted: it timestamps every frame with true virtual time. The participant machines can
  only send frames, which n7 logs for what they claim to be; Renode records what each machine's
  own transmitter gave out, so a frame under another station's number is found.
- The stations' clock offsets and drifts are set by the `.resc` (trusted) as an NVIC
  frequency (Hz, not ppm); a station cannot read network time except through beacons.

## 10. Implementation tasks (DeepSeek)

1. `qn-sp` spike (done: qn-sp4-table2, cz-qn-det1): the sensor path, clock drift in Hz and
   late boot, cost and determinism of 8 machines, 7 with sensors; still to fix: draining the
   last FIFO burst.
2. `qn-01` generator: `quake_gen.py` (event draw, waveforms, RESD writer, truth JSON) + tests
   that recover Pd and M from the generated acceleration.
3. `qn-02` n7 firmware (beacon, faults F4/F5, sniffer log with true time, gateway), `gen_resc.py`,
   smoke run with a scripted test station.
4. `qn-03` reference station + centre passing everything; then the starters (core and full).
5. `qn-04` validator (labkit), entrypoint, Dockerfile, problem.md, hints, instructor notes.
6. `qn-05` mutation matrix (>= 12 mutations), determinism, cost; then persona sessions.

## Spike results (2026-12-15)

- Section 2/4/6: sensor path is memory-mapped `QnAccel` at 0x50001000, IRQ 62, ~2.5 wall s
  per virtual s (1 machine), 3.8 (4), 9.2 (7+1), 1.58 GiB; last FIFO burst not drained
  (75/100, 375/500) must be fixed (qn-sp4-table2).
- Section 4: serial execution is required for identical logs; `SetGlobalSerialExecution true`
  makes 2 machine runs identical, without it 3 runs differ (cz-qn-det1).
- Section 2/4/7: the polled I2C path cannot fit 72 virtual s (about 47 wall s per virtual s
  for two sensor machines; 6.44 M instructions per 0.5 virtual s against 0.2 M idle)
  (cz-qn-det1; qn-resd2 16.5 wall s per virtual s).
- Section 4/9: sensor-path `t` timestamps differ between two identical runs; checks use
  virtual-time tolerances, not exact log equality (qn-sp4-table2).
- Section 4/9: drift is set in Hz, `NOMINAL_HZ * (1 + ppm / 1e6)`; adding ppm as Hz to
  168 MHz is about 1.07 ppm, so 180 "ppm" was 180 Hz (spike review).

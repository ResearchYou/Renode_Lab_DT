# QuakeNet: earthquake early warning for Bucharest

The Vrancea zone bends the Carpathians about 150 km north-east of Bucharest. Its earthquakes
start deep (90-150 km), so the first, weak P waves reach the mountain stations quickly, while
the destructive S waves need about 45 seconds to reach the city. On 4 March 1977 an M7.4
Vrancea earthquake killed about 1,500 people in Bucharest. An early-warning network can give
the city 20-30 seconds of warning: enough to stop trains and lifts, open fire-station doors
and get children under their desks.

A university runs a cheap backup network: six MEMS accelerometer stations in the Vrancea
hills, joined by one shared radio channel to a processing centre. The station firmware was
lost with a laptop. Your job is to write the core-level station firmware for an STM32F4
Discovery board, starting from a starter that builds and boots but does nothing useful yet.
The processing centre for the core lab is the organisers' prebuilt reference; you write the
station only.

Time is real time: **1 virtual second = 1 second**. The test run lasts 45 virtual seconds and
replays a synthetic deep earthquake. As in a real network, a quarry truck shakes one station
with 12-18 Hz noise, one sensor dies during the run and reads a flat line from then on, every crystal drifts and one
station boots late, one PICK collides with interference on the radio, acknowledgements of PICKs
get lost, and the beacons go missing for 8 seconds.

Every run draws a new event, new noise and a noise floor for each station, the drift of each station's crystal, the number of acknowledgements each station loses, the station whose sensor dies, the moment it dies and the time of the
beacon gap, **after** your firmware is built. Constants from an earlier run do not help; the
report names the seed so that the organisers can replay it.

## Glossary

| Term | Meaning |
|---|---|
| P / S wave | First compressional / later shear wave of an earthquake. P is weak and arrives first; S is the damaging wave. |
| PICK | The station's report of the P-wave arrival time to the network. |
| TDMA | Time-division multiple access: the channel is divided into fixed slots in a 200 ms superframe, one per sender. No collisions when everyone stays in their slot. |
| Superframe | One 200 ms TDMA period (`QN_SUPERFRAME_US = 200000`), aligned to network time 0 and divided into the eight slots in "TDMA timing". |
| Beacon | Frame from the trusted network controller `n7`, carrying network time, the superframe number and the ACK bitmap. |
| ACK bitmap | One byte in the BEACON payload whose bit k (`1 << k`) is set when station k's frame in the previous superframe arrived intact. |
| Heartbeat | Periodic station status frame: clock time, health/sync/trigger status, noise RMS. |
| Noise RMS | The deviation RMS of Z over the last 5 s, see "Deviation RMS vs raw RMS". |
| STA/LTA | Short-term average / long-term average trigger ratio: STA is the mean squared 1-10 Hz band-passed Z over the last 50 samples (0.5 s), LTA the mean over the last 1000 samples (10 s), and the ratio STA/LTA rises on an impulsive arrival. |
| Group delay | The delay of the STA/LTA ratio peak behind the onset because the STA window averages the past 50 samples; `QN_STA_GROUP_DELAY_SAMPLES = 25` samples (0.25 s) is subtracted from the trigger crossing to get the pick time. |
| Holdover | Continuing to compute network time from the last learned clock offset and drift while beacons are missing. |
| Biquad | A second-order IIR filter section (two poles, two zeros); the detector's 1-10 Hz band-pass is two cascaded RBJ biquad sections stepped by `qn_biquad_step`. |
| Deviation RMS vs raw RMS | Deviation RMS is the RMS about the sliding-window mean (square root of the variance), so the constant 1 g of a dead sensor gives 0; raw RMS includes that 1 g mean and stays about 1000 mg even on a flat line. |
| CRC-16/CCITT-FALSE | Frame checksum: polynomial 0x1021, initial value 0xFFFF, sent high byte first. |
| Flat line | A dead sensor reading a perfect constant (exactly 1 g on Z). One station's sensor dies during every run; which one, and when, is drawn. Until then it measures like the others. |
| Working station | A station whose sensor does not die. |
| ppm | Parts per million: a crystal that is 100 ppm fast gains 100 us per second. |
| F1..F6 | The scripted faults your firmware must survive (see "Faults you must survive"). |

## The network, board and roles

Eight Renode machines run Zephyr 4.4.1 on the `stm32f4_disco` board. Every machine has two
UARTs:

- **USART2** is the Zephyr console for your log lines (useful to debug, never graded).
- **USART3** is connected to the shared radio hub. The channel delivers bytes almost
  instantly and does not emulate baud, but a frame's **air time is charged as if the radio
  ran at 9600 baud: 1.042 ms per byte**. Simultaneous senders interleave byte by byte, so a
  frame sent outside its slot corrupts everyone.

Machines:

| Machine | Role | Firmware |
|---|---|---|
| n1..n6 | Stations S1..S6 | Your `station.elf` (one ELF; the station id comes from the role word) |
| n0 | Processing centre | Organisers' prebuilt reference (core level) |
| n7 | Network controller | Trusted: beacons, network time master, radio sniffer, fault injection |

One station (not S3, S4 or S5) has a sensor that dies during the run. S2 boots late; S3 is next to a quarry road; S4's first PICK is hit by interference; every station can
lose acknowledgements of its PICK (F6).

### Role word

The station id is read at boot from the memory word at `0x080FC000`. In the network run the
station id (1..6) is in bits 0..7 of the role word. The scripted test stations used by the
organisers put the id in bits 8..15 instead; the starter's `main()` already accepts both and
falls back to station 1. You do not need to change this.

## Clocks: local time is not network time

Every machine has its own clock, running fast or slow by a drift that stays the same for a whole run.
Each station's drift is drawn anew for every run, up to 550 ppm either way. Stations boot at different offsets after virtual time 0. The
trusted controller n7's clock **is network time**, and every TDMA slot is aligned to network
time 0.

`now_us()` in `main.c` returns the station's local time in microseconds from
`k_cycle_get_64()`. `k_uptime` / `now_us()` are **not** network time. The only way to learn
network time is the beacon's first payload field: n7 puts the true network time of the beacon's
first byte on the air, and your radio driver timestamps the first byte's local receive time
(`rx_t_us`). From those pairs you estimate the offset (and drift) between the station clock and
network time, and keep using that estimate while beacons are missing (holdover). At 400 ppm a
clock that only keeps the last offset is 3.2 ms off after 8 s. The timers TIM1 to TIM14, the
RTC and the watchdog are not present on this board: the cycle counter behind `now_us()` is the
only clock. The starter's `net_now()` in `main.c` is `qn_sync_net_now()` at this instant: use
it wherever you need network time.

## The accelerometer: QnAccel

The station board has a memory-mapped accelerometer model `QnAccel` at **`0x50001000`** with
a level interrupt on **NVIC line 62**. Constants are in `firmware/include/quakenet.h`.

| Offset | Name | Use |
|---|---|---|
| `0x00` | `CTRL` | Read: 1 while feeding. Write bit 0 = 1 to start the sample timer. |
| `0x04` | `X` | Oldest sample in the FIFO, X axis, signed 32-bit **micro-g**. Does not pop. |
| `0x08` | `Y` | Oldest sample, Y axis, micro-g. Does not pop. |
| `0x0C` | `Z` | Oldest sample, Z axis, micro-g. **Reading Z pops** that sample from the FIFO. |
| `0x14` | `COUNT` | Number of samples waiting in the FIFO. Reading `COUNT` lowers the IRQ. |
| `0x18` | `PERIOD` | Sample period in milliseconds (10 ms = 100 Hz). |

Properties you must design for:

- The timer produces one sample every 10 ms (100 Hz) after `CTRL` is written. Samples are
  returned as signed micro-g; `QN_ONE_G` is 1000, so divide by 1000 to get mg.
- The FIFO holds 32 samples and the IRQ is raised when 25 samples are waiting (or when the
  feed has ended with samples left). It is **not** a per-sample interrupt. The ISR must
  drain the FIFO in a loop until `COUNT` is 0: read `X`, `Y`, `Z` (Z pops), repeat. The
  `main()` starter already writes `PERIOD = 10`, records `accel_start_us` and starts the
  timer with `CTRL = 1`.
- Because samples arrive in bursts, **do not timestamp a sample with the time the ISR runs**.
  A sample's time is its position on the 10 ms grid: sample index `k` (starting at 0) was
  produced at `accel_start_us + (k + 1) * 10 ms`, in local time. The starter declares
  `sample_index` for this.
- The ISR pushes samples into `sample_ring` (Z in mg, local timestamp) and gives
  `sample_sem`; `sensor_thread` drains the ring into `process_sample()`. The ring has
  `SAMPLE_RING_LEN` entries; do not write past a full ring, and always wake the consumer.

## Radio frame format

Every frame, on the air and in the logs, is:

```
0x7E | len | type | src | seq | payload (len-3 bytes) | crc16 high | crc16 low
```

- `len` counts `type`, `src`, `seq` and `payload` (so the frame is `len + 4` bytes).
- Maximum frame size is 24 bytes; maximum payload is 17 bytes. A station frame in its slot
  must be **at most 14 bytes** (see TDMA timing).
- `src` is the sender: 0 is n7, 1..6 are stations S1..S6, 7.. is unused here. A station sends
  under its own number only.
- `seq` tells copies of a frame from a new one: a retransmission repeats the `seq` of the first
  transmission. A HEARTBEAT carries `sf / 10` (low 8 bits) of the superframe it is sent in, and
  this is checked; a PICK carries whatever your station gives it (`next_seq` in the starter).
- Multi-byte integer fields in payloads are **little-endian**. The helpers `qn_put_u16`,
  `qn_put_u32`, `qn_get_u16`, `qn_get_u32` in `quakenet.h` do this for you.
- `crc16` is CRC-16/CCITT-FALSE (polynomial `0x1021`, init `0xFFFF`) computed over the
  bytes `len .. payload`, sent high byte first. `qn_crc16`, `qn_frame_build`,
  `qn_frame_decode` and `qn_air_us` are provided.

### Message types

| Type | Name | Sender | Payload (length) |
|---|---|---|---|
| `0x01` | `BEACON` | n7 | network time of first byte (`u32`, us), superframe number (`u16`), ACK bitmap (`u8`) — 7 bytes |
| `0x10` | `HEARTBEAT` | station, every 10th superframe (2 s) | the station's prediction, from its own clock model (offset and drift), of the network time at which the frame's first byte will leave the radio (`u32`, us), status (`u8`), noise RMS (`u16`, ug) — 7 bytes |
| `0x11` | `PICK` | station | P arrival network time (`u32`, units of 100 us), peak acceleration in the first second after the pick (`u16`, units of 0.1 mg) — 6 bytes |

BEACON details: the ACK bitmap has bit `k` (`1 << k`) set when the frame sent by station
`k` in the **previous superframe** arrived intact. The beacon's superframe number is the
superframe `t / 200 ms` of its first byte. The starter's `on_beacon()` already parses the
payload, calls `qn_sync_on_beacon(&netclock, t_first_us, rx_net_us)` and
`qn_retx_on_ack(&retx, rx_ack, station_id, rx_net_us / QN_SUPERFRAME_US)`.

HEARTBEAT status bits:

- bit 0 (`0x01`): sensor healthy;
- bit 1 (`0x02`): clock synced (`netclock.synced`: at least one beacon has arrived);
- bit 2 (`0x04`): detector triggered (an event is being tracked; informative, not graded).

The 16-bit noise RMS is the Z-axis deviation RMS in micro-g (`health.rms_mg * 1000`).
`serve_slot()` builds and sends it.

PICK details: the first field is the detected P arrival **in network time**, scaled to
100 us units (`pick_t_us / 100`). The second field is not graded at core level: the starter
sends 0. Each working station sends **one PICK per
event**, within 2 s of the P arrival and never before it; retransmissions are copies of it
(same `seq`, same pick time).

## TDMA timing

One superframe is **200 ms** (`QN_SUPERFRAME_US = 200000`), aligned to network time 0:

| Slot | Offset in superframe | Length | Owner |
|---|---|---|---|
| 0 | 0 ms | 20 ms | n7 beacon |
| 1..6 | 20 + 20*(k-1) ms | 20 ms | station k |
| 7 | 140 ms | 40 ms | centre |
| guard | 180 ms | 20 ms | nobody |

Air time is `bytes * 1042 us`. The longest station frame, the **14-byte** HEARTBEAT, takes 14.6 ms of a
20 ms slot, whatever your firmware does. That leaves 5.4 ms: the first byte of the first frame in your
slot goes out **at most 5.4 ms after the slot starts**, and not before the slot. This start is what is
graded. Aim at 2 ms after the slot starts (`QN_SLOT_LEAD_US`): these 2 ms are your margin for clock
error, and the 3.4 ms behind them are for the wake-up delay. The reference starts at 3.4 ms at the latest.
`sleep_until()` in `main.c` sleeps until a given network time; `ctrl_thread` calls
`serve_slot(sf)` in your slot window. `main()` gives it a higher priority than `sensor_thread`, so that a
batch of samples does not hold up a frame: leave it so. `serve_slot()` must still check the time after waking and
send nothing if it has missed the slot.

Retransmission rule, for PICKs only: a sent PICK is pending until a beacon has your ACK bit set.
The beacon of superframe `sf` speaks about superframe `sf - 1`. If your bit is 0 there, send the
same PICK (same `seq`) again in your slot of superframe `sf`, and so on: at most **3**
retransmissions, so at most 4 transmissions in four consecutive superframes. When the bit is 1,
stop. Your bit is 1 only if every frame you sent in that superframe arrived intact. While
beacons are missing there is no answer: keep the PICK pending, send nothing, and act on the next
beacon you receive. HEARTBEATs are never retransmitted; their time would be old.

Slot priority when two frames are due: if a PICK (new or retransmitted) and the periodic
HEARTBEAT fall in the same superframe, send both in that slot: the PICK first, then the
HEARTBEAT immediately after it in the same `serve_slot()` call (two independent `if`s, not
an `if`/`else`). Together they charge 28 ms of air time, more than the slot has. This is the one
exception to the air-time rule: the hub does not pace bytes, both frames arrive, and only the
start of the first frame of a slot is judged. Do not drop the HEARTBEAT or postpone it to
the next superframe.

## What is already in the starter

All files are under `firmware/`:

| File | State |
|---|---|
| `CMakeLists.txt`, `prj.conf`, `app.overlay` | Complete Zephyr build for `stm32f4_disco`; USART2 console, USART3 radio, 2 kHz fixed tick (no tickless drift), no changes needed. |
| `include/quakenet.h` | Complete participant datasheet: frame helpers, CRC, accelerometer registers, TDMA constants, thresholds, and the station-logic structs/function declarations. |
| `src/main.c` | Complete Zephyr app: radio UART driver with first-byte local timestamps, beacon frame parser, sensor thread/ring, logging, `send_frame()`, `sleep_until()`, slot scheduler, and `process_sample()` glue. The two TODOs in this file are `accel_isr` (TODO 1) and `serve_slot` (TODO 6). |
| `src/quakenet.c` | Plain C11 (no Zephyr, host-testable). The biquad initialisers and `qn_biquad_step()` are complete; the detector, network-clock, health and retransmission functions are stubs (TODOs 2, 3, 5, 6). |
| `tests/test_quakenet.c`, `tests/Makefile` | Host test gate: `make` builds with `-Wall -Wextra -Werror` and runs checks for CRC, frames, biquads, STA/LTA on a synthetic step, sync/holdover, flat-line health and missing-ACK retransmission. |

## Your task: five TODO groups (core level)

Read `firmware/include/quakenet.h` first; the structs you fill in are already declared and
the glue code in `main.c` already calls them. Do **not** change the frame format, the TDMA
slots, the payload layouts, the beacon parser, the radio driver or `process_sample()`'s
caller contract.

1. **Sensor (`TODO 1`, `accel_isr` in `firmware/src/main.c`)** — drain the `QnAccel` FIFO on
   the level IRQ, convert each Z sample to mg, attach its local timestamp from the 10 ms
   sample index, push it into `sample_ring` and wake `sensor_thread` with `sample_sem`.
   Current stub discards one sample and returns, so the detector never sees data.

2. **Network-clock sync (`TODO 2`, `qn_sync_on_beacon` and `qn_sync_net_now` in
   `firmware/src/quakenet.c`)** — from each beacon's local receive time and network time,
   estimate the station-to-network offset and drift (for example a least-squares regression
   over the last 8 beacons; see `struct qn_sync`: `drift_ppm_x1000` is the slope in us per us
   times 1e9, so -180000 for a crystal 180 ppm fast), and convert any local timestamp to
   network time with that model. While beacons are missing (fault F5), continue with the
   learned offset and drift (holdover). Current stubs leave `synced` false, so the station
   never transmits.

3. **Detection (`TODO 3`, `qn_detector_step` in `firmware/src/quakenet.c`)** — run an STA/LTA
   detector on the band-passed Z sample that `process_sample()` feeds in: STA window 0.5 s (50
   samples), LTA window 10 s (1000 samples), trigger ratio `QN_TRIGGER_RATIO` (**4.0**), re-arm
   below `QN_REARM_RATIO` (**1.5**). Compare ratios only after `n >= QN_LTA_SAMPLES` (1000) and
   skip the comparison while `lta <= 1e-4` (mg squared). This is what a window looks like that a dead
   sensor has emptied: running sums then hold their rounding residue only, and the ratio of two
   residues can be anything, a pick included. Noise is over a hundred times this floor. The background noise alone takes the ratio over
   4.0 several times in a run, for up to half a second. The confirmation rule is: when `armed`
   and the ratio first reaches `QN_TRIGGER_RATIO`, set `pending` and store that sample's index
   in `pending_n`; the ratio must then stay at or above `QN_TRIGGER_RATIO` on each of the next
   `QN_STA_SAMPLES` (50) samples: the first crossing plus 50 more, 51 consecutive samples at or
   above 4.0. Indices start at 0 and `n` counts the samples taken in, the current one included,
   so the current sample's index is `n - 1` and the pick is confirmed when `n - 1 - pending_n
   >= QN_STA_SAMPLES`. Example: the ratio first reaches 4.0 at the sample of index 1500 (`n` =
   1501 then); if it stays there, the sample of index 1550 (`n` = 1551) confirms, and `pick_n`
   = 1500 - 25 = 1475. Any sample below `QN_TRIGGER_RATIO` before then clears `pending`, and a
   later crossing can start a new pending window. On confirmation set `triggered = true`,
   `armed = false`, `pending = false`, `trigger_n = pending_n`, and take the pick time from
   sample `pick_n = pending_n - QN_STA_GROUP_DELAY_SAMPLES` (0.25 s before the first crossing,
   not the confirmation sample); set `pick_valid = true` and return true once. After a pick,
   wait for the ratio to fall below `QN_REARM_RATIO` (1.5) before setting `triggered = false`
   and `armed = true` again. The P wave is vertical and in the 1-10 Hz band; the F1 truck is
   12-18 Hz and outside it. Update the `struct qn_detector` fields the glue reads (`n`,
   `pending`, `triggered`, `armed`, `trigger_n`, `pick_n`, `pick_valid`) and return true once
   when a pick is produced. `process_sample()` turns the first pick you return into the PICK
   with its network timestamp and ignores later ones (a run has one event).

4. **Health (`TODO 5`, `qn_health_step` in `firmware/src/quakenet.c`)** — maintain the sliding
   5 s window (500 samples) of Z and its deviation RMS (until 500 samples are in, over those
   there are). A station is unhealthy (`health.ok = false`) when that RMS is below **0.05 mg**;
   a dead sensor reads a constant 1 g (so subtract the window mean, do not use the RMS of the
   raw 1 g reading). Report the current noise RMS in `health.rms_mg` (mg; HEARTBEAT converts to
   ug). The sensor that dies does so between 12 and 24 s into the run, without a word: its station
   must report 1 in every HEARTBEAT sent before that and 0 in every HEARTBEAT sent 7 s or more after it
   (in these 7 s either is accepted); every working station must report 1 in every HEARTBEAT. The 7 s are there
   because the window holds 5 s and samples arrive up to 0.25 s late, so a right station can need 5.25 s.

5. **TDMA send and retransmission (`TODO 6`: `serve_slot` in `firmware/src/main.c`, plus
   `qn_retx_on_ack` and `qn_retx_on_sent` in `firmware/src/quakenet.c`)** — wait for your
   slot using network time (`sleep_until()`), send a queued or retransmitted PICK, and send
   a HEARTBEAT in every 10th superframe (`sf % 10 == 0`) with the current network time,
   status bits and noise RMS, from the first beacons to the end of the run. Follow the
   retransmission rule of "TDMA timing" (`QN_MAX_RETRANSMITS`).

The full-level TODOs (Pd/AMP, centre association/location/magnitude/alert) are not part of
this core lab.

## Faults you must survive

| Id | Kind | What happens | What your firmware must do |
|---|---|---|---|
| F1 | Quarry truck at S3 | Strong 12-18 Hz bursts on every axis | No PICK from the truck: the 1-10 Hz band-pass removes it and the detector must not trigger on brief broadband noise. |
| F2 | One sensor dies | Between 12 and 24 s, at one station: from then on Z is a perfect flat line (constant 1 g) | HEARTBEAT status bit 0 = 1 until then, 0 from 7 s after; no PICK from that station. |
| F3 | Late station S2, drifting crystals | S2 boots 1.2 s late; every station's crystal is off by up to 550 ppm, drawn per run | Sync from beacons; HEARTBEAT time within 2 ms of network time from 2 s after each station's first beacon. |
| F4 | Radio collision on S4's first PICK | Interference bytes hit S4's first PICK; its ACK bit is 0 in the next beacon | Retransmit the same PICK in the next superframe, intact. |
| F5 | Missing beacons | 40 consecutive beacons are not sent (an 8 s gap) | Hold over the clock model: HEARTBEAT time stays within 2 ms and nobody transmits outside their slot. |
| F6 | Lost acknowledgements | The first copies of a station's PICK arrive, but the ACK bit stays 0: none, one, two or three of them, drawn per station and run. With three lost, no copy is acknowledged (at least one station of a run). S4 loses its collided copy and up to two more, or all. | Retransmit until a beacon says 1, at most three times, then stop. |
| F9 | Pump at S5 | A pump of 4 to 6 Hz runs until about 15 s and for a good second harder: the ratio stays just below 4.0 | No PICK from it: compare with 4.0. |
| F10 | Lid at S1 or S4 | Somebody closes the lid of the station at about 7 s, before the detector compares | No PICK; the noise RMS is that of the last 500 samples, the lid included while it is among them. |

## The checks and scoring

Four checks look at your code, its build and the detector bench, one at the run as a whole, seven at the radio. Those
seven are judged from the log of the trusted n7 sniffer (its receive times are the true ones) against
the event's truth file; a record of what each station's radio sent tells who sent a frame:

- `build` (build, weight 1): the Zephyr `stm32f4_disco` ELF builds.
- `native-tests` (build, weight 1): your `src/quakenet.c` compiles without a warning and gives the
  right answer in every case of the host suite. The cases follow the rules of
  `firmware/tests/test_quakenet.c`; some numbers in them are drawn per run.
- `detector-bench` (functional, weight 3): your detector is also run on a bench with longer traces
  than the 45 s network run. Trusted firmware for one station board links your `src/quakenet.c`
  and headers as the station firmware does, feeds it eight traces of 60 s at 100 Hz drawn from the
  run's seed (four with an event and a disturbance of the scenario's kinds, two with a disturbance
  and no event, two with an event and no disturbance; every P arrives between 15 s and 50 s and a
  disturbance of an event trace ends 11 to 40 s before the P), through your band-pass and
  `qn_detector_step`, and prints one line per trace with the sample index of every pick. Each trace
  is compared with the specified detector's answer on the same samples: the same number of picks,
  each within **100 ms** (10 samples) of the specified detector's pick, and none where it has none.
  In a `detector-bench` message a *trace* is one of the eight trace lines (`trace i`, its kind
  `event+disturbance`, `disturbance` or `event`, and the disturbance kind `truck`, `pump`, `lid` or
  `knock`), a *pick* is the sample index `qn_detector_step` puts in `detector.pick_n` when it
  returns true, the *specified detector* is the rule of TODO 3 (51 samples at or above 4.0), the
  *model's pick* is its pick on the same trace, and the *tolerance* is 100 ms at 100 Hz. A bench
  that prints fewer trace lines than traces fails this check; it is not void.
- `station-audit` (functional, weight 3): the station's picks on the bench traces, the audit
  run only. Your station firmware, as built for the network run, plays the eight bench traces on
  six stations with the network controller; its PICKs are judged like the detector bench's, and
  the message names the trace, the expected pick sample and what it got. Passes when all eight
  traces are right; not run without `QN_AUDIT=1`.

**The audit.** The run that decides your grade has one stage more: your station firmware, as built for the network run, runs twice more on six stations whose ground motion is the eight bench traces, and the network controller's picks are judged like the bench's (check `station-audit`). It shows that the detector the bench saw is the one your station runs. It takes about six minutes more, so the everyday run leaves it out and reports `station-audit` as not run. To see it yourself: `QN_AUDIT=1 bash /workspace/scripts/entrypoint.sh`.
- `trusted-inputs` (security, weight 1): nothing that ran during your build or the host suite has
  changed the grader's files.
- `run-completes` (robustness, weight 1): the emulation gets to 45 s. Firmware that never sleeps
  uses up its processor time before that.
- `heartbeat-rate` (functional, weight 1): every station sends a HEARTBEAT every 2 s (at most
  100 ms early or late), the first one at most 4.1 s after its first beacon, until the end, each
  with its `seq`.
- `sync-accuracy` (timing, weight 3): in every HEARTBEAT from 2 s after the station's first
  beacon, the network time is within **2 ms** of n7's receive time of its first byte, also in the
  beacon gap, and status bit 1 is 1.
- `tdma-discipline` (timing, weight 3): every station frame is intact (S4's collided PICK
  excepted), at most 14 bytes long, starts in its sender's slot and comes from the station whose
  number it carries; the first one in a slot starts at most **5.4 ms** after the slot does.
- `pick-accuracy` (functional, weight 3): every working station sends an intact PICK whose pick
  time is within **100 ms** of the true P arrival at that station, at most 2 s after the arrival.
- `no-false-pick` (robustness, weight 2): no PICK from the dead sensor, none with a pick time
  more than 100 ms before the P arrival, none sent before the time it reports, and one PICK per
  station. This is what catches F1 and noise.
- `sensor-health` (robustness, weight 1): status bit 0 as in TODO 5, and the noise RMS: below
  50 ug at the dead sensor from 7 s after it died, within 20 % of the RMS of the station's last 500
  samples at the others and at that one before it died (compared from 10 s on to the end: the truck and
  the earthquake count as well).
- `retransmit` (robustness, weight 1): S4 repeats its collided PICK, intact, in the next
  superframe; every station repeats its PICK in consecutive superframes until a beacon
  acknowledges it, at most 3 times; an acknowledged PICK is not repeated.

The run is **passed** only when every check passes; the score is the sum of the weights of the
passing checks (of 24). A build or a host suite that fails ends the run there: the emulated
network does not start and the checks after it are reported as **not run**. Their weights still
count in the total. A failed check prints what it saw, for example `S1 no HEARTBEAT` or
`S6 (dead sensor) status bit 0 = 1 at t=...` (`t` is network time in microseconds). If the
platform could not judge a run, the run is **void**: nothing is passed or failed; run again. A run
that your firmware keeps from finishing is failed (`run-completes`), not void. A run stopped by its
processor budget fails only when it had done less than half of its planned time; from half on the lab
repeats it and nobody is blamed. A run also ends at once, and fails, when your code jumps to an
address where the chip has neither RAM nor flash; the report names the address.

A wrong PICK also gets a line of evidence: the specified detector, replayed by the organisers on
that station's samples around your PICK.

| Field | Meaning |
|---|---|
| `pick_t` | the pick time in your PICK (network time, s) |
| `trigger_t` | the first crossing nearest to `pick_t` + 0.25 s; that time itself if there is no crossing within 1 s |
| `ratio_at_trigger` | STA/LTA at `trigger_t`; below 4.0 means that the specified detector sees no crossing there |
| `consecutive_ge_4.0` | how many samples in a row the ratio stays at or above 4.0 from there; a PICK needs 51 |
| `p_arrival` | the true P arrival at that station |

## How to run

- **Native host tests** (fast, no Renode): `cd firmware/tests && make`. It compiles with
  `gcc -std=c11 -Wall -Wextra -Werror` and prints `N checks, M failed`. The untouched starter
  fails the detector, sync, health and retransmission tests; the CRC, frame and biquad tests
  pass.
- **Network run**: press **Run** in the IDE, or from a shell
  `./.lab run --image <tag> --firmware . --collect /workspace/output`. The run builds your
  `firmware/`, runs 45 virtual seconds of n7 plus S1..S6 with a new synthetic event and faults
  F1..F6, F9 and F10, and writes `output/results.json` and `output/report.html`. `results.json` uses
  labkit's format (`schema: "labkit.results/1"`) with one entry per check (`id`, `group`,
  `passed`, `weight`, `detail`) and a `verdict`; the run exits 0 when all checks pass, 1 when
  one fails and 3 when it is void. The full trusted evidence log is copied to `output/logs/n7.log` (the report
  embeds only a tail of it); only n7's log is graded. Your stations' `ST ...` console lines
  on USART2 are useful for debugging but never graded.

The run takes about 3 minutes of wall time because eight Renode machines run 45 virtual
seconds. Your firmware must never spin or poll the clock in a busy loop: sleep with
`k_sleep` / `k_usleep` / semaphores so Renode can fast-forward idle time. The starter's
threads already sleep.

## Where to start

1. Run the untouched starter once (or `cd firmware/tests && make` first). It builds and
   prints `ST <id> boot: starter with TODOs 1,2,3,5,6 pending ...`. The host suite
   fails, so expect a pass on `build`, a FAIL on `native-tests` that names the wrong cases, and
   the rest not run: the network starts once `native-tests` passes.
2. Read `firmware/include/quakenet.h` and the TODO comments in `firmware/src/main.c` and
   `firmware/src/quakenet.c`. Each TODO names the concept, file and function.
3. Implement **TODO 1** (`accel_isr`) and **TODO 5** (`qn_health_step`) first: they are the
   shortest. `make` tells you about TODO 5; TODO 1 shows in the network run.
4. Implement **TODO 2** (`qn_sync_on_beacon`, `qn_sync_net_now`). Once the station is synced,
   `ctrl_thread` starts calling `serve_slot()`.
5. Implement **TODO 6** (`serve_slot`, `qn_retx_on_ack`, `qn_retx_on_sent`): start with the
   HEARTBEAT every 10th superframe, then the queued PICK and retransmission.
6. Implement **TODO 3** (`qn_detector_step`), the STA/LTA detector and P pick, last. When `make`
   passes, start the network run: `heartbeat-rate`, `sync-accuracy` and `sensor-health` first,
   then the PICKs. Watch for false triggers from the noise floor (about 0.6 to 1.2 mg, another
   one at each station) and the S3 truck.
7. If you get stuck, ask for the next hint (the organisers have an ordered ladder, from gentle
   to specific) and inspect your own `ST ...` lines in the console log. Re-run after every change.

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
with 12-18 Hz noise, one sensor has died and reads a flat line, one station has a drifty
crystal and boots late, one PICK collides with interference on the radio, and a short burst
of beacons goes missing.

## Glossary

| Term | Meaning |
|---|---|
| P / S wave | First compressional / later shear wave of an earthquake. P is weak and arrives first; S is the damaging wave. |
| PICK | The station's report of the P-wave arrival time to the network. |
| TDMA | Time-division multiple access: the channel is divided into fixed slots in a 200 ms superframe, one per sender. No collisions when everyone stays in their slot. |
| Beacon | Frame from the trusted network controller `n7`, carrying network time, the superframe number and the ACK bitmap. |
| Heartbeat | Periodic station status frame: clock time, health/sync/trigger status, noise RMS. |
| STA/LTA | Short-term average / long-term average energy ratio trigger used to detect an impulsive arrival. |
| Holdover | Keeping the network-clock estimate (offset and drift) while beacons are missing. |
| CRC-16/CCITT-FALSE | Frame checksum: polynomial 0x1021, initial value 0xFFFF, sent high byte first. |
| Flat line | A dead sensor reading a perfect constant (in this lab S5 reads exactly 1 g on Z). |
| F1..F5 | The scripted faults your firmware must survive (see "Faults you must survive"). |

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

Stations S1, S2, S3, S4 and S6 have working sensors. S5 has the dead flat-line sensor. S2
boots late and its crystal runs fast; S3 is next to a quarry road; S4's first PICK is hit by
interference.

### Role word

The station id is read at boot from the memory word at `0x080FC000`. In the network run the
station id (1..6) is in bits 0..7 of the role word. The scripted test stations used by the
organisers put the id in bits 8..15 instead; the starter's `main()` already accepts both and
falls back to station 1. You do not need to change this.

## Clocks: local time is not network time

Every machine has its own clock, running fast or slow by a fixed small drift of tens to a
couple of hundred ppm, and stations boot at different offsets after virtual time 0. The
trusted controller n7's clock **is network time**, and every TDMA slot is aligned to network
time 0.

`now_us()` in `main.c` returns the station's local time in microseconds from
`k_cycle_get_64()`. `k_uptime` / `now_us()` are **not** network time. The only way to learn
network time is the beacon's first payload field: n7 puts the true network time of the
beacon's first byte on the air, and your radio driver timestamps the first byte's local
receive time (`rx_t_us`). From those pairs you estimate the offset (and drift) between the
station clock and network time, and keep using that estimate while beacons are missing
(holdover). The clock checks compare your HEARTBEAT timestamps with n7's true receive time
to within 2 ms (3 ms while the beacon gap lasts).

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
  produced at `accel_start_us + (k + 1) * 10 ms`. The starter declares `sample_index` for
  this.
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
  must be **at most 15 bytes** (see TDMA timing).
- `src` is the sender: 0 is n7, 1..6 are stations S1..S6, 7.. is unused here.
- `seq` counts per sender. A retransmission repeats the same `seq`.
- Multi-byte integer fields in payloads are **little-endian**. The helpers `qn_put_u16`,
  `qn_put_u32`, `qn_get_u16`, `qn_get_u32` in `quakenet.h` do this for you.
- `crc16` is CRC-16/CCITT-FALSE (polynomial `0x1021`, init `0xFFFF`) computed over the
  bytes `len .. payload`, sent high byte first. `qn_crc16`, `qn_frame_build`,
  `qn_frame_decode` and `qn_air_us` are provided.

### Message types

| Type | Name | Sender | Payload (length) |
|---|---|---|---|
| `0x01` | `BEACON` | n7 | network time of first byte (`u32`, us), superframe number (`u16`), ACK bitmap (`u8`) — 7 bytes |
| `0x10` | `HEARTBEAT` | station, every 10th superframe (2 s) | network time of the frame's first byte by the station's clock (`u32`, us), status (`u8`), noise RMS (`u16`, ug) — 7 bytes |
| `0x11` | `PICK` | station | P arrival network time (`u32`, units of 100 us), peak acceleration in the first second after the pick (`u16`, ug x 10) — 6 bytes |

BEACON details: the ACK bitmap has bit `k` (`1 << k`) set when the frame sent by station
`k` in the **previous superframe** arrived intact. The beacon's superframe number is the
superframe `t / 200 ms` of its first byte. The starter's `on_beacon()` already parses the
payload, calls `qn_sync_on_beacon(&netclock, t_first_us, rx_net_us)` and
`qn_retx_on_ack(&retx, rx_ack, station_id, rx_net_us / QN_SUPERFRAME_US)`.

HEARTBEAT status bits:

- bit 0 (`0x01`): sensor healthy;
- bit 1 (`0x02`): clock synced;
- bit 2 (`0x04`): detector triggered (an event is being tracked);

and the 16-bit noise RMS is the Z-axis deviation RMS in micro-g (`health.rms_mg * 1000`).
`serve_slot()` builds and sends it; at core level `seq` is `sf / 10` (the starter's reference
does this, and any per-sender increasing sequence is fine as long as frames decode).

PICK details: the first field is the detected P arrival **in network time**, scaled to
100 us units (`pick_t_us / 100`). The second field is the peak acceleration in the first
second after the pick in 0.1 mg units; the core PICK check only grades the pick time, so
sending 0 in that field is valid at core level. Each working station sends **one PICK per
event**.

## TDMA timing

One superframe is **200 ms** (`QN_SUPERFRAME_US = 200000`), aligned to network time 0:

| Slot | Offset in superframe | Length | Owner |
|---|---|---|---|
| 0 | 0 ms | 20 ms | n7 beacon |
| 1..6 | 20 + 20*(k-1) ms | 20 ms | station k |
| 7 | 140 ms | 40 ms | centre |
| guard | 180 ms | 20 ms | nobody |

A frame must start at least **2 ms after** its slot starts and its air time must end at
least **2 ms before** the slot ends. Air time is `bytes * 1042 us`. For a 20 ms station slot
that leaves 16 ms of air time, so a station frame is at most **15 bytes** (the 13-byte PICK
and 14-byte HEARTBEAT both fit). `sleep_until()` in `main.c` sleeps until a given network
time; `ctrl_thread` calls `serve_slot(sf)` in your slot window. `serve_slot()` must still
check the time after waking and send nothing if it has missed the slot.

Retransmission rule: a station keeps a sent frame pending until a beacon's ACK bitmap says
its bit arrived. If the next beacon's bit for your station is 0, retransmit the frame with
the same `seq` in your slot in the next superframe, at most **3** times total. Fault F4
drops S4's first PICK this way.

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
   over the last 8 beacons; see `struct qn_sync`), and convert any local timestamp to
   network time with that model. While beacons are missing (fault F5), continue with the
   learned offset and drift (holdover). Current stubs leave `synced` false, so the station
   never transmits.

3. **Detection (`TODO 3`, `qn_detector_step` in `firmware/src/quakenet.c`)** — run an
   STA/LTA detector on the band-passed Z sample that `process_sample()` feeds in: STA window
   0.5 s (50 samples), LTA window 10 s (1000 samples), trigger ratio **4.0**, re-arm below
   **1.5**. A brief noise fluctuation must not cause a false PICK (the P wave is vertical and
   in the 1-10 Hz band; the F1 truck is 12-18 Hz and outside it). The core pick time is the
   trigger time minus the STA group delay (`QN_STA_GROUP_DELAY_SAMPLES = 25` samples); with
   the 100 Hz rate, `pick_n = trigger_crossing_n - 25`. Update the `struct qn_detector`
   fields the glue reads (`n`, `pending`, `triggered`, `armed`, `trigger_n`, `pick_n`,
   `pick_valid`) and return true once when a pick is produced. Produce at most **one PICK
   per event**; `process_sample()` turns the returned pick into the PICK payload with the
   network timestamp.

4. **Health (`TODO 5`, `qn_health_step` in `firmware/src/quakenet.c`)** — maintain the
   sliding 5 s window (500 samples) of Z and its deviation RMS. A station is unhealthy
   (`health.ok = false`) when that RMS is below **0.05 mg**; a dead sensor reads a constant
   1 g (so subtract the window mean, do not use the RMS of the raw 1 g reading). Report the
   current noise RMS in `health.rms_mg` (mg; HEARTBEAT converts to ug). S5 must report
   status bit 0 = 0 within 10 s; every working station must report bit 0 = 1.

5. **TDMA send and retransmission (`TODO 6`: `serve_slot` in `firmware/src/main.c`, plus
   `qn_retx_on_ack` and `qn_retx_on_sent` in `firmware/src/quakenet.c`)** — wait for your
   slot using network time (`sleep_until()`), send a queued or retransmitted PICK, and send
   a HEARTBEAT in every 10th superframe (`sf % 10 == 0`) with the current network time,
   status bits and noise RMS. Track sent frames as pending, clear them when the beacon's
   ACK bit for `station_id` is set, and schedule a retransmission with the same `seq` when
   it is missing (at most `QN_MAX_RETRANSMITS = 3`). Never transmit outside your slot and
   keep every frame within 15 bytes.

The full-level TODOs (Pd/AMP, centre association/location/magnitude/alert) are not part of
this core lab.

## Faults you must survive

| Id | Kind | What happens | What your firmware must do |
|---|---|---|---|
| F1 | Quarry truck at S3 | Strong 12-18 Hz bursts on every axis | No PICK from the truck: the 1-10 Hz band-pass removes it and the detector must not trigger on brief broadband noise. |
| F2 | Dead sensor at S5 | Z is a perfect flat line (constant 1 g), all run | HEARTBEAT status bit 0 = 0 within 10 s of boot; no PICK from S5. |
| F3 | Drifty, late station S2 | Boots late with a fast crystal (tens..hundreds ppm) | Sync from beacons and report HEARTBEAT within 2 ms of network time from 2 s after its first beacon. |
| F4 | Radio collision on S4's first PICK | Interference bytes hit S4's first PICK; its ACK bit is 0 in the next beacon | Retransmit the same PICK (same `seq`) in S4's slot in the next superframe, intact. |
| F5 | Missing beacons | Five consecutive beacons are not sent (a 1 s gap) | Hold over the clock model so HEARTBEAT time stays within 3 ms; nobody transmits outside their slot. |

## The checks and scoring

A run is judged only from the trusted n7 sniffer log against the event's truth file. The
core run reports one PASS/FAIL line per check with the numbers behind it:

- `native-tests` (build, weight 1) — the host suite `firmware/tests` builds cleanly and
  passes (CRC vectors, frames, biquads, STA/LTA, sync/holdover, health, retransmission).
- `build` (build, weight 1) — the Zephyr `stm32f4_disco` ELF builds.
- `heartbeat-rate` (functional, weight 1) — every station sends one HEARTBEAT per 2 s
  (within ± one 200 ms superframe), at least two in the run.
- `sync-accuracy` (timing, weight 3) — for every station, each HEARTBEAT from 2 s after its
  first beacon has its reported network time within **2 ms** of n7's true first-byte receive
  time (**3 ms** during the F5 beacon gap). The detail line prints `n`, p95 and max error.
- `pick-accuracy` (accuracy, weight 3) — each working station (S1, S2, S3, S4, S6) sends an
  intact PICK whose pick time is within **± 100 ms** of the true P arrival at that station.
- `no-false-pick` (robustness, weight 2) — no PICK from S5, and no PICK from any station
  before the first true P arrival (this is what catches F1 and noise false triggers).
- `sensor-health` (robustness, weight 1) — S5's HEARTBEAT status bit 0 is 0 within 10 s, and
  every other station's bit 0 is 1 on every HEARTBEAT.
- `retransmit` (robustness, weight 1) — under F4, S4's first PICK is not intact, the next
  beacon has ACK bit 4 = 0, and S4's retransmission (same `seq`) arrives intact in slot 4 of
  the next superframe.

The run is **passed** only when every check passes; the reported score is the sum of the
weights of passing checks. A failed check prints a readable reason, for example
`S1 no HEARTBEAT`, `S5 bit0=1 at t=...`, `S4 no PICK`, or `S5 PICK before P arrival ...`.

## How to run

- **Native host tests** (fast, no Renode): `cd firmware/tests && make`. It compiles with
  `gcc -std=c11 -Wall -Wextra -Werror` and prints `N checks, M failed`. The untouched starter
  fails the detector, sync, health and retransmission tests; the CRC, frame and biquad tests
  pass.
- **Network run**: press **Run** in the IDE, or from a shell
  `./.lab run --image <tag> --firmware . --collect /workspace/output`. The run builds your
  `firmware/`, runs 45 virtual seconds of n7 plus S1..S6 with the synthetic event and faults
  F1..F5, and writes `output/results.json` and `output/report.html`. `results.json` uses
  labkit's format (`schema: "labkit.results/1"`) with one entry per check (`id`, `group`,
  `passed`, `weight`, `detail`) and an overall `passed`; the run exits 0 only when all
  checks pass. The console log `output/logs/n<k>.log` (your `ST ...` lines on USART2) is
  useful for debugging but never graded; only n7's log is evidence.

The run takes about 3 minutes of wall time because eight Renode machines run 45 virtual
seconds. Your firmware must never spin or poll the clock in a busy loop: sleep with
`k_sleep` / `k_usleep` / semaphores so Renode can fast-forward idle time. The starter's
threads already sleep.

## Where to start

1. Run the untouched starter once (or `cd firmware/tests && make` first). It builds and
   prints `ST <id> boot: starter with TODOs 1,2,3,5,6 pending ...`. Expect passes on
   `no-false-pick` (there are no PICKs yet) and build, and readable FAILs on
   `heartbeat-rate`, `sync-accuracy`, `pick-accuracy`, `sensor-health` and `retransmit`.
2. Read `firmware/include/quakenet.h` and the TODO comments in `firmware/src/main.c` and
   `firmware/src/quakenet.c`. Each TODO names the concept, file and function.
3. Implement **TODO 1** (`accel_isr`) and **TODO 5** (`qn_health_step`) first: they are the
   shortest and let you see `ST ...` debug lines and health values.
4. Implement **TODO 2** (`qn_sync_on_beacon`, `qn_sync_net_now`). Once the station is synced,
   `ctrl_thread` starts calling `serve_slot()`.
5. Implement **TODO 6** (`serve_slot`, `qn_retx_on_ack`, `qn_retx_on_sent`): start with the
   HEARTBEAT every 10th superframe, then the queued PICK and retransmission. Run and check
   `heartbeat-rate`, `sync-accuracy` and `sensor-health`.
6. Implement **TODO 3** (`qn_detector_step`), the STA/LTA detector and P pick, last. Watch
   for false triggers from the 1 mg noise floor and the S3 truck; a single sample whose
   ratio crosses 4.0 is not enough.
7. If you get stuck, read `docs/hints.md` (an ordered hint ladder from gentle to specific)
   and inspect your own `ST ...` lines in the console log. Re-run after every change.

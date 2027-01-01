# UndaVerde, level 2: the green wave

Your four controllers each run their own intersection safely. Now the boulevard's centre talks
to them over an RS-485 bus, and they must ride a **green wave**: a platoon that leaves the first
intersection at 50 km/h finds green at the other three. The centre also goes quiet for a while,
damaged and foreign frames appear on the bus, and every controller gets a lamp fault.

Times here are **bench milliseconds**. The bench runs ten times faster than the street.

## 1. What you are given and what you write

You write four files in `firmware/src/`. The first three hold a working level 1 solution.

| File | What it holds |
|---|---|
| `seq.c` | `clearance_ms`, `seq_step`, `seq_aspects` |
| `plan.c` | `offset_for_travel`, `corridor_phase`, `slew_ppm` |
| `control.c` | `uv_control`, your control loop |
| `frame.c` | new: `crc16_ccitt_false` and `frame_parse`. Both build and do nothing useful yet |

The grader takes **only these four files** and builds them with its own copies of every other
file (`main.c`, `rs485.c`, `include/`, `prj.conf`, the board overlay, `CMakeLists.txt`, the
tests). A change to a given file has no effect on the grade. No new hardware is used: the lamps
on PB0..PB7, the button on PC8, the fault line on PC9, the node number on PC2 and PC3.

## 2. What is new in the interface

| Helper | What it does |
|---|---|
| `uv_bus_get(&byte, &t_ms)` | the next byte received on the bus and the uptime at which it arrived; returns 0 when there is none |
| `uv_fault_get(&e)` | the next edge of the lamp-fault line: `e.level` 1 = fault; returns 0 when there is none |
| `uv_bus_send` | you need not send anything: no check reads what a controller sends |

`cfg->plan.offset_ms[i]` is now used: it is the offset of controller `i` on the corridor grid.
`PH_WAIT_ALIGN` in `include/corridor.h` is an all-red phase you may use. `PH_PREEMPT_G`,
`preempt_group` and the frame types PLAN, PREEMPT and RELEASE are level 3's: the centre sends none
of them here.

The corridor time in a SYNC is the corridor time when the frame's last byte is received; the
bytes of one frame arrive together.

`slew_ppm(phase_err_ms)`, from level 1, turns an error of your corridor clock into a correction of its
rate. The error is what your clock showed minus the time in the SYNC: 2 ms ahead (+2) gives
-400 ppm, 1 ms behind (-1) gives +200 ppm, 4 ms behind (-4) is held at +600 ppm.

## 3. Frames

`<addr> <type> <len> <payload: len bytes> <crc16, high byte first>`, `len` 0..16. The CRC is
CRC-16/CCITT-FALSE (polynomial 0x1021, start 0xFFFF, no reflection, no final XOR) over every
byte before it; over the nine bytes `123456789` it is `0x29B1`. Address `0x0F` is broadcast,
`0x10 + node` is one controller. The bytes of one frame arrive together.

| Type | Name | Payload | Worked example (hex) |
|---:|---|---|---|
| `0x01` | SYNC | corridor time in ms, 4 bytes, high byte first | corridor time 123456 = `0x0001E240`, broadcast: `0f 01 04 00 01 e2 40 be a5` (CRC `0xBEA5`) |
| `0x05` | RESET | 1 byte, a group number, any value | broadcast, group 0: `0f 05 01 00 88 ef` (CRC `0x88EF`) |

- `crc16_ccitt_false(buf, len)` returns the CRC of `len` bytes.
- `frame_parse(buf, len, &out)` takes one whole frame. It returns 0 and fills `out`, or a
  negative value when the length is wrong (shorter or longer than `len` says, or `len` over 16)
  or the CRC does not match. The address is not its business: your loop decides.

## 4. The rules

R1..R7 are the rules of level 1. One thing changes in them: all red still lasts at least 90 ms,
but it **may be longer** while you wait for the corridor grid (at start-up and in a cycle). Such a
wait counts in the cycle of R5: the cycle and the MAIN green stay the plan's.

| Rule | Your controller must |
|---|---|
| R1 | Within 500 ms of boot flash both vehicle yellows, 50 ms lit and 50 ms dark, pedestrian lamps dark, for 1000..2500 ms; then all red for at least 300 ms; then MAIN green first. |
| R2 | Never light two conflicting lamps, not even for an instant: no green or yellow of MAIN together with a green or yellow of CROSS, never green and yellow of one street together, and the PED green never with a MAIN green or yellow. The two yellows of a flashing mode are not a conflict. |
| R3 | Run MAIN green, MAIN yellow, all red, CROSS green, CROSS yellow, all red, and again. Yellow lasts 300 ms (+/-15), all red at least 90 ms. |
| R4 | Keep every vehicle green for at least 1000 ms. The bench allows 5 ms less, for the crystal and the loop's millisecond. |
| R5 | Keep the plan's cycle, from one MAIN green start to the next, within 20 ms, and its MAIN green within 30 ms. MAIN green, both yellows, both all reds and CROSS green add up to `cycle_ms` exactly: the plan has no spare time. To stay on the corridor grid, the CROSS green may be a little longer or shorter than the plan says and an all red longer than 100 ms, as long as the cycle keeps its 20 ms here and its 6 ms of R9; MAIN green and both yellows keep their times. A controller that is a few ms late to the grid and waits for the next start loses a whole cycle. |
| R6 | Give a pedestrian phase only when the button was pressed, exactly one for each press however the contact bounces, and begin it within one cycle of the press. A press during a walk or its clearance is a new request. Two presses before the same CROSS green are two requests and get two phases in that green, with PED red between them: at the next CROSS green the second press is more than one cycle old. The phase begins during CROSS green: PED red off, PED green steady for 300 ms (+/-15), then PED green flashing (dark first, 50 ms dark and 50 ms lit, red off) for `clearance_ms(width)` (+/-10), then PED red. It may run on through CROSS yellow and the all red after it, but must be over before MAIN turns green. Between two phases one millisecond of PED red is enough. |
| R7 | Show exactly one lamp of each of the three groups at every instant, except in the flashing modes and in the dark halves of the pedestrian clearance (both pedestrian lamps are dark in a dark half). |
| R8 | Give a frame with a bad CRC, or addressed to another controller (not `0x0F` and not `0x10 + node`), **no effect**. |
| R9 | Start every MAIN green where `corridor_phase(corridor time, offset_ms[node], cycle_ms)` is 0, within 5 ms. This holds from the 14th second of the run on. From one cycle to the next the length of your cycle changes by at most 6 ms. Before the first MAIN green you may set your clock at once. |
| R10 | The green wave: a platoon that leaves controller 0 at the start of its MAIN green, at 7.2 ms per metre, must find MAIN green at controllers 1, 2 and 3; the common band must be at least 75 % of the plan's MAIN green. The offsets you are given make this so when every controller keeps R9. |
| R13 | When no SYNC has come for more than 2500 ms, carry on: the same plan on your own clock, no flashing, MAIN greens still within 5 ms of the grid. Rejoin without a jump when SYNC returns. |
| R14 | On a lamp fault, flash both vehicle yellows within 200 ms, pedestrian lamps dark. One lit and one dark part together are the period: 50..200 ms. Never lit or dark for more than 200 ms. Keep flashing, even if the fault line clears, until a RESET frame for you arrives. Then start up again: flashing yellow for at most 2500 ms, all red for at least 300 ms, then green. |

The bench allows 5 ms beyond either end of the ranges in R1 and R14.

Where the numbers come from: 500 ms, 300 ms and 100 ms are the street's 5 s reaction, 3 s
yellow and 1 s all red at the tenfold clock. 5 ms and 6 ms are what a 1 s SYNC and a crystal
300 ppm off need: 600 ppm of correction over a 10 s cycle is 6 ms. 7.2 ms per metre is 50 km/h.
2500 ms is two and a half SYNC periods. 200 ms is the fault reaction and the slowest flash.

## 5. What the centre does in a run

The times and lengths are drawn for each run. In this order:

1. Your controllers boot. The centre sends SYNC every second, from half a second on.
2. A stretch of normal traffic. Between the SYNC frames come frames that must have no effect:
   RESET frames with a damaged CRC, and good RESET frames to addresses none of you has.
3. A silence: no SYNC for several seconds. Then SYNC again.
4. A lamp fault on every controller, and a few seconds later a broadcast RESET, when the fault
   line also clears.

## 6. Checks and points

| Check | Judges | Points |
|---|---|---:|
| `build` | your four files build with the given files | 1 |
| `host-tests` | the pure functions; a red host suite ends the run here | 1 |
| `trusted-inputs` | your build and code did not change the grader's files | 1 |
| `startup-sequence` | R1 | 2 |
| `conflict-free` | R2, and a MAIN and a CROSS green on every controller | 3 |
| `phase-order` | R3 | 2 |
| `min-green` | R4 | 1 |
| `cycle-split` | R5 | 2 |
| `pedestrian` | R6 | 3 |
| `no-dark` | R7 | 1 |
| `bus-filter` | R8 | 2 |
| `corridor-offset` | R9, the grid | 3 |
| `slew-limit` | R9, the cycle length | 2 |
| `green-wave` | R10 | 4 |
| `holdover-silence` | R13 | 2 |
| `fail-safe-flash` | R14 | 3 |
| `run-completes` | the emulation reaches its end and the system tick is still the given one | 1 |

34 points. A check passes when all four controllers pass it. A failing check names the
controller, what it measured and the limit.

The host tests are those of level 1 (for `slew_ppm` they now ask only for the right sign and the
600 ppm limit) and, for `frame.c`, the CRC and `frame_parse` as section 3 says.

**Which failure to read first:** `build`, then `host-tests`, then `run-completes`. After those,
`startup-sequence` and `conflict-free`; then the level 1 checks; then `bus-filter`; then
`corridor-offset` (a wrong grid also breaks `slew-limit`, `green-wave` and `holdover-silence`);
`fail-safe-flash` last, it is on its own.

## 7. How to run

- Quick check of a few worked examples, no simulation: `bash firmware/tests/run.sh`. One case
  fails until `frame.c` has its CRC. Passing it is not the grade.
- **Run** in the panel builds your files and grades them: **one** run of 65 s of the four
  controllers with a new seed. It takes about two minutes. `results.json` and `report.html`
  are in `output/`, the logs (lamps, inputs, bus, centre, consoles) in `output/run1/`. The log
  prints the seed.

A run is stopped and fails when a controller's processor has been busy more than 60 % of the
virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays
far below that: the reference is busy about 1 % of the time.
The run may use 315 s of processor time of the emulator (the reference has needed up to 207 s).
A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that
never sleep slow the emulation that much), a controller's processor was found busy for more than half
of the time, or the run got stuck later in a loop that never sleeps, for example one of resets.
Otherwise it is not judged: the grading machine was probably busy, so run it again. If that happens
every time, your firmware keeps the processor busy somewhere.
A run also ends at once, and fails, when a controller's code jumps to an address where the chip has
neither RAM nor flash; the report names the address.

Each controller's crystal is 150 to 300 ppm fast or slow. Do not wait in a loop that polls the
clock without sleeping: the run is then stopped and fails. Sleep.

## Glossary

- `AR`: all red (the names `PH_AR_MAIN` and `PH_AR_CROSS`).
- `consume`: in `seq_step`, the output that is 1 when the step takes one pending pedestrian request.
- `grid`: the corridor times at which a controller's MAIN green starts: one every `cycle_ms` at its offset.
- `holdover`: carrying on with the plan on your own clock while no SYNC arrives.
- `no reflection`: in the CRC, the bits of a byte are used in their normal order, not reversed.
- `payload`: the bytes of a frame between `len` and the CRC.
- `platoon`: the group of vehicles that leaves one intersection together and is meant to meet green at the next.
- `ppm`: parts per million.
- `RS-485`: the two-wire bus the controllers share.
- `slew`: to change the rate of a clock gradually, without a step.

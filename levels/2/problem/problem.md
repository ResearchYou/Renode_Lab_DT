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
`PH_WAIT_ALIGN` in `include/corridor.h` is an all-red phase you may use.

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

All rules of level 1 (R1..R7) still hold on every controller. What level 2 changes in them:
all red still lasts at least 90 ms, but it **may be longer** while you wait for the corridor grid
(at start-up and in a cycle); the cycle of R5 and the MAIN green stay the plan's.

| Rule | Your controller must |
|---|---|
| R1 | (level 1) Within 500 ms of boot flash both vehicle yellows, 50 ms lit and 50 ms dark, for 1000..2500 ms; then all red for at least 300 ms; then MAIN green first. |
| R2, R4, R7 | (level 1) No conflicting lamps at any instant; every vehicle green at least 1000 ms; one lamp in each group outside the flashing modes. |
| R3 | (level 1) MAIN, yellow 300 (+/-15), all red, CROSS, yellow 300 (+/-15), all red, and again. |
| R5 | (level 1) The plan's cycle within 20 ms and its MAIN green within 30 ms. |
| R6 | (level 1) One pedestrian phase per press, within one cycle; walk 300 (+/-15), clearance `clearance_ms(width)` (+/-10). |
| R8 | Give a frame with a bad CRC, or addressed to another controller (not `0x0F` and not `0x10 + node`), **no effect**. |
| R9 | Start every MAIN green where `corridor_phase(corridor time, offset_ms[node], cycle_ms)` is 0, within 5 ms. This holds from the 14th second of the run on. From one cycle to the next the length of your cycle changes by at most 6 ms. Before the first MAIN green you may set your clock at once. |
| R10 | The green wave: a platoon that leaves controller 0 at the start of its MAIN green, at 7.2 ms per metre, must find MAIN green at controllers 1, 2 and 3; the common band must be at least 75 % of the plan's MAIN green. The offsets you are given make this so when every controller keeps R9. |
| R13 | When no SYNC has come for more than 2500 ms, carry on: the same plan on your own clock, no flashing, MAIN greens still within 5 ms of the grid. Rejoin without a jump when SYNC returns. |
| R14 | On a lamp fault, flash both vehicle yellows within 200 ms, pedestrian lamps dark: period 50..200 ms, never lit or dark for more than 200 ms. Keep flashing, even if the fault line clears, until a RESET frame for you arrives. Then start up again: flashing yellow for at most 2500 ms, all red for at least 300 ms, then green. |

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
  controllers with a new seed. It takes about two minutes. `results.json`, `report.html`
  and the logs (lamps, inputs, bus, centre, consoles) are in the output directory. The log
  prints the seed.

The run may use 200 s of processor time of the emulator: firmware that sleeps between events
stays well under it (the reference has needed up to 129.5 s).
A run stopped at this limit before half of its virtual time fails. One stopped at half or later is not
judged: the grading machine was probably busy, so run it again; if that happens every time, your
firmware keeps the processor busy somewhere.

Each controller's crystal is 150 to 300 ppm fast or slow. Do not wait in a loop that polls the
clock: the emulation then runs very slowly, is stopped and the run fails.

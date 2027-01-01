# UndaVerde, level 3: a new plan and an emergency

Your controllers ride the green wave, ride out silence and flash on a lamp fault. Now the
centre changes the signal plan while traffic flows, and an emergency vehicle needs one direction
green: **preemption**.

Times here are **bench milliseconds**. The bench runs ten times faster than the street.

## 1. What you are given and what you write

You write the same four files in `firmware/src/`: `seq.c`, `plan.c`, `control.c`, `frame.c`.
They hold a working level 2 solution. What is new and empty is `plan_decode` at the end of
`frame.c`: it builds and decodes nothing. The loop in `control.c` passes over PLAN, PREEMPT and
RELEASE frames, and hands `seq_aspects` a constant 0 as `preempt_group`. `seq_aspects` itself knows
`PH_PREEMPT_G`: green for the group in `preempt_group` (0 = MAIN, 1 = CROSS), red for the other,
and PED red whatever `ped_mode` says.

The grader takes **only these four files** and builds them with its own copies of every other
file (`main.c`, `rs485.c`, `include/`, `prj.conf`, the board overlay, `CMakeLists.txt`, the
tests). A change to a given file has no effect on the grade. No new hardware or helper is used.

## 2. Frames

`<addr> <type> <len> <payload: len bytes> <crc16, high byte first>`, CRC-16/CCITT-FALSE, address
`0x0F` broadcast, `0x10 + node` one controller, as at level 2. All numbers in a payload are sent
high byte first.

| Type | Name | Payload | Worked example (hex) |
|---:|---|---|---|
| `0x01` | SYNC | u32 corridor time, ms | time 123456: `0f 01 04 00 01 e2 40 be a5` |
| `0x02` | PLAN | u16 cycle, u16 MAIN green, u16 offsets of controllers 0..3 | cycle 8000, MAIN 3000, offsets 0, 1798, 3598, 5398: `0f 02 0c 1f 40 0b b8 00 00 07 06 0e 0e 15 16 22 67` |
| `0x03` | PREEMPT | u8 group: 0 = MAIN, 1 = CROSS | CROSS: `0f 03 01 01 2a 6e` |
| `0x04` | RELEASE | u8 group, the one preempted | CROSS: `0f 04 01 01 af fe` |
| `0x05` | RESET | u8 group, any value | group 0: `0f 05 01 00 88 ef` |

## 3. The new pure function

`plan_decode(f, p)` reads a parsed PLAN frame into `p`: `cycle_ms`, `main_ms`, the four
`offset_ms` and `cross_ms`, which is what is left of the cycle after the MAIN green, two yellows
of 300 and two all reds of 100. It returns 0, or a negative value when the frame's type is not
PLAN, its payload is not 12 bytes, or the MAIN green is not shorter than the cycle. A PLAN whose
`cycle_ms - main_ms` is under 800 is accepted: `cross_ms` is then 0.

## 4. The rules

R11 and R12 are new. The others are those of level 2, word for word, and your files already keep
them. The bench allows 5 ms beyond either end of the ranges in R1 and R14.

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
| R11 | Take a new plan at a cycle boundary, never in the middle of a green that would then break R4 or the sequence, and have a MAIN green on the **new** plan's grid (within 5 ms) within two new cycles of the PLAN frame. From then on every check judges the new cycle, MAIN green and offsets, so a firmware that ignores PLAN fails many checks at once. Example: a PLAN with a cycle of 8000 ms arrives 1000 ms into an old cycle; it is taken at the end of that cycle, and a MAIN green on the new grid starts within 16000 ms of the frame. |
| R12 | On PREEMPT give the commanded group green within 2500 ms, keeping yellow, all red, the minimum green and a running pedestrian phase (walk and clearance finish first). Hold it until RELEASE. Then be back on the grid, a MAIN green within 5 ms of its offset, within two cycles. |
| R13 | When no SYNC has come for more than 2500 ms, carry on: the same plan on your own clock, no flashing, MAIN greens still within 5 ms of the grid. Rejoin without a jump when SYNC returns. |
| R14 | On a lamp fault, flash both vehicle yellows within 200 ms, pedestrian lamps dark. One lit and one dark part together are the period: 50..200 ms. Never lit or dark for more than 200 ms. Keep flashing, even if the fault line clears, until a RESET frame for you arrives. Then start up again: flashing yellow for at most 2500 ms, all red for at least 300 ms, then green. |

While a plan change or a preemption is under way, R5 and the grid rules (R9, R10) do not judge the
cycles it disturbs: none that touches the time from PREEMPT to two cycles and 500 ms after RELEASE,
or from the PLAN frame to two new cycles and 100 ms after it. Yellow, all red, minimum green,
conflicts and the pedestrian clearance are judged always. A pedestrian press just before or during a
preemption or a plan change may be served later than one cycle, but it must be served.

Where the numbers come from: 2500 ms is 25 s on the street, enough for the longest pedestrian
clearance, a yellow and an all red. For example, a walk starts at 1000 ms of a CROSS green on a
9600 mm crossing (clearance 9600 / 12 = 800 ms) and PREEMPT comes 50 ms later: the walk has 250 ms
left, then 800 ms of clearance, 300 ms of CROSS yellow and 100 ms of all red, so the commanded
green comes 250 + 800 + 300 + 100 = 1450 ms after PREEMPT, inside 2500 ms, and the CROSS green
lasted 2100 ms. Two cycles is one to reach the boundary and one to get on the grid. 800 ms of a
cycle are its two yellows and two all reds.

## 5. What the centre does in a run

The times and lengths are drawn for each run. In this order:

1. Your controllers boot; SYNC comes every second.
2. PREEMPT for one group, sent while a pedestrian phase is running at one of the intersections,
   and some seconds later RELEASE.
3. A PLAN frame with a new cycle, split and offsets.
4. A silence: no SYNC for several seconds.
5. A lamp fault on every controller, then a broadcast RESET.

Damaged and foreign RESET frames appear throughout the middle of the run.

## 6. Checks and points

Levels 1 and 2 (34 points, as before) and:

| Check | Judges | Points |
|---|---|---:|
| `plan-change` | R11 | 2 |
| `preemption` | R12 | 3 |

39 points. The host tests add `plan_decode` and the PREEMPT frame.

**Which failure to read first:** `build`, then `host-tests`, then `run-completes`. Then
`conflict-free`, `min-green`, `phase-order` and `pedestrian`: they show a command obeyed the
wrong way. Then `plan-change`: while it fails, `cycle-split`, `corridor-offset`, `slew-limit`,
`green-wave` and `holdover-silence` usually fail with it, because they are judged against the new
plan. `preemption` next.

## 7. How to run

- Quick check: `bash firmware/tests/run.sh`. One case fails until `plan_decode` is written. It is
  not the grade.
- **Run** in the panel builds your files and grades them: **one** run of 90 s of the four
  controllers with a new seed. It takes about three minutes. `results.json` and `report.html`
  are in `output/`, the logs in `output/run1/`. The log prints the seed.

A run is stopped and fails when a controller's processor has been busy more than 60 % of the
virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays
far below that: the reference is busy about 1 % of the time.
The run may use 425 s of processor time of the emulator (the reference has needed up to 282 s).
A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that
never sleep slow the emulation that much), a controller's processor was found busy for more than half
of the time, or the run got stuck later in a loop that never sleeps, for example one of resets.
Otherwise it is not judged: the grading machine was probably busy, so run it again. If that happens
every time, your firmware keeps the processor busy somewhere.
A run also ends at once, and fails, when a controller's code jumps to an address where the chip has
neither RAM nor flash; the report names the address.

Do not wait in a loop that polls the clock without sleeping: the run is stopped and fails.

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
- `u8`, `u16`, `u32`: an unsigned number of 1, 2 or 4 bytes, high byte first.

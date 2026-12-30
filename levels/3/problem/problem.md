# UndaVerde, level 3: a new plan and an emergency

Your controllers ride the green wave, ride out silence and flash on a lamp fault. Now the
centre changes the signal plan while traffic flows, and an emergency vehicle needs one direction
green: **preemption**.

Times here are **bench milliseconds**. The bench runs ten times faster than the street.

## 1. What you are given and what you write

You write the same four files in `firmware/src/`: `seq.c`, `plan.c`, `control.c`, `frame.c`.
They hold a working level 2 solution. What is new and empty is `plan_decode` at the end of
`frame.c`: it builds and decodes nothing.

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
PLAN, its payload is not 12 bytes, or the MAIN green is not shorter than the cycle.

## 4. The rules

All rules of levels 1 and 2 still hold (R1..R10, R13, R14). The bench allows 5 ms beyond either
end of the ranges in R1 and R14. In short: start-up sequence; no
conflicting or dark lamps; yellow 300 (+/-15), all red at least 90 ms; every vehicle green at
least 1000 ms; the plan's cycle (+/-20) and MAIN green (+/-30); one pedestrian phase per press,
walk 300 (+/-15), clearance from the width (+/-10); bad and foreign frames ignored; MAIN green
on the corridor grid within 5 ms, corrected by at most 6 ms a cycle; a wave band of 75 %; no
flash in silence; fail-safe flash within 200 ms until RESET.

| Rule | Your controller must |
|---|---|
| R11 | Take a new plan at a cycle boundary, never in the middle of a green that would then break R4 or the sequence, and have a MAIN green on the **new** plan's grid (within 5 ms) within two new cycles of the PLAN frame. From then on the new cycle, MAIN green and offsets are the ones judged. |
| R12 | On PREEMPT give the commanded group green within 2500 ms, keeping yellow, all red, the minimum green and a running pedestrian phase (walk and clearance finish first). Hold it until RELEASE. Then be back on the grid, a MAIN green within 5 ms of its offset, within two cycles. |

While a plan change or a preemption is under way, R5 and the grid rules do not judge the cycles
it disturbs. Yellow, all red, minimum green, conflicts and the pedestrian clearance are judged
always. A pedestrian press just before or during a preemption or a plan change may be served
later than one cycle, but it must be served.

Where the numbers come from: 2500 ms is 25 s on the street, enough for the longest pedestrian
clearance, a yellow and an all red. Two cycles is one to reach the boundary and one to get on
the grid. 800 ms of a cycle are its two yellows and two all reds.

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
  controllers with a new seed. It takes about three minutes. `results.json`, `report.html` and
  the logs are in the output directory. The log prints the seed.

The run may use 250 s of processor time of the emulator: firmware that sleeps between events
stays well under it (the reference has needed up to 181.2 s).
A run stopped at this limit before half of its virtual time fails. One stopped at half or later is not
judged: the grading machine was probably busy, so run it again; if that happens every time, your
firmware keeps the processor busy somewhere.

Do not wait in a loop that polls the clock: the run is stopped and fails.

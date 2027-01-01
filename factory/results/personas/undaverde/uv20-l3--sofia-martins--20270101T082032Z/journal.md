# Journal of Sofia Martins

## Block 1, start (min 0)
Sat down and read `problem/problem.md` carefully, plus `renode/README.md`, the four files in
`firmware/src/`, `firmware/include/corridor.h` and the sample test.

What the task asks: write `plan_decode` in `frame.c`, and add level 3 behaviour in `control.c`
(plan change, preemption, release, RESET after lamp fault). The four files are what get graded.

Abbreviations/terms I had to look for in the statement or glossary:
- `u32`, `u16`, `u8` in the frame table: I think these are unsigned integers of 32/16/8 bits
  (not actually defined in the statement or glossary, I am guessing from the names).
- `hex`, `ms`, `mm`: milliseconds/millimetres, hex means base 16 (used in examples).
- `CRC-16/CCITT-FALSE`: mentioned in section 2, not defined in the glossary. `crc16_ccitt_false`
  is already given in `frame.c` and passes the sample test.
- `AR`: defined in glossary = all red (`PH_AR_MAIN`, `PH_AR_CROSS`).
- `ppm`: defined in glossary = parts per million.
- `RS-485`: defined in glossary = the two-wire bus.
- `slew` (in `slew_ppm`): not defined; from the code comment it is the rate correction in ppm.
- `offset_ms`: not defined by a sentence; from R9/R10 and `corridor_phase` I read it as the
  phase of the controller's MAIN green inside the cycle.
- `payload` / `frame`: not formally defined, but section 2 shows the byte layout.
- `preemption`: section intro says an emergency vehicle needs one direction green.
- `platoon`: not defined; from R10 it is a group of cars leaving controller 0 at 7.2 ms/m.
- `holdover-silence`: only appears in section 6 check list, never defined; R13 describes it
  as carrying on without SYNC.
- `grid`: not defined; in context it is the time points where `corridor_phase(...) == 0`.
- `ID`/`IDE`: in the tool description, not in the lab statement; I ignore them.
- Romanian names/abbreviations: none in the statement as far as I see.

Math notes before coding:
- Frame: `<addr> <type> <len> <payload: len bytes> <crc16, high byte first>`. All payload
  numbers big endian (high byte first).
- PLAN payload: u16 cycle, u16 MAIN green, u16 offsets[2..5] for controllers 0..3 = 12 bytes.
  Worked example: `1f 40` = 8000, `0b b8` = 3000, offsets 0000, 0706=1798, 0e0e=3598,
  1516=5398. Check: `0x1f40` = 8000, `0x0bb8` = 3000.
- `cross_ms = cycle_ms - main_ms - 2*300 - 2*100 = cycle_ms - main_ms - 800`.
  For the sample test: 8000 - 3000 - 800 = 4200. Matches the test comment.
- `plan_decode` returns <0 if type != PLAN, len != 12, or main >= cycle (MAIN not shorter
  than cycle). Otherwise fills cycle_ms, main_ms, offset_ms[0..3], cross_ms and returns 0.

Plan for this block: implement `plan_decode` in `frame.c` (only the pure function, no control
changes yet), then run `check` to see the sample tests. I will not touch control.c until the
pure function is green because it is the foundation and the statement says one host test
fails until `plan_decode` is written.

Did: wrote `plan_decode` in `frame.c` using the existing `be16` helper. Checked type == PLAN
and len == 12, decoded cycle and main, rejected main >= cycle, decoded the four offsets, set
cross_ms = cycle - main - 800. I used unsigned `800u` for the two yellows (2*300) and two all
reds (2*100). Did not add a guard for cycle - main < 800 because the statement only lists
three failure conditions; I noted that as a possible edge ambiguity.

Ran `check`: `tests: 10 cases, 0 failed`. Good, the pure function example passes.
Feeling: confidence 3/5, frustration 1/5. The decoding itself is clear; the hard part will
be the control loop timing rules R11/R12, which use many abbreviations from the statement
and the given level 2 code that I still need to map out.
Next: read `control.c` again line by line and draw the phase/timing state machine on paper
before touching it.

## Block 2 (min 20)
Read `control.c` again. The existing level 2 loop already handles SYNC, RESET (any RESET
frame restarts the start-up flash) and the fault line (`PH_FAIL_FLASH` until RESET), and
`clock_at` already carries on after silence > SILENCE_MS (R13). So the new work is only the
PLAN, PREEMPT and RELEASE frames and the phase transitions around them.

Notes on timing (the numbers matter):
- R4 minimum green is 1000 ms; `CUT_GREEN_MS` in the code is 1300 ms and the comment says it
  is the shortest a green may be cut. I will use that when cutting a green for preemption.
- Yellow 300 ms, all red 100 ms (constants in `seq.c`, I will write the same numbers locally
  or reuse `seq_step` where possible).
- R12 allows 2500 ms to give the preempted group green. Cutting after 1300 + yellow 300 +
  all red 100 = 1700 ms fits inside 2500 ms, and a running pedestrian phase (walk 300 +
  clearance) is supposed to finish first; the statement says 2500 ms is enough for the
  longest clearance + yellow + all red.
- R11 plan change: adopt `next_plan` at the next cycle boundary (when the old cycle would
  return to MAIN green), then wait in `PH_WAIT_ALIGN` for the new plan's grid. That gives one
  new-plan cycle for the grid, inside the two cycles R11 allows.

Did this block: added variables `next_plan`, `have_next_plan`, `preempt_cmd`, `preempt_in`,
`rejoin`, and frame handlers in the `bus_frame` loop: valid PLAN decoded with `plan_decode`
sets `have_next_plan`; PREEMPT with len 1 and group 0/1 sets `preempt_cmd`; RELEASE with the
same group clears it; RESET also clears preemption state. `bus_frame` already filters bad
CRC and foreign addresses (R8), so those frames never reach the handlers.

Ran `check`: still 10 cases, 0 failed, so the additions compile and did not break the pure
tests. I have not changed the phase state machine yet, so level 3 behaviour is not active.
Feeling: confidence 2/5, frustration 2/5. The rules R11/R12 are clear in words but easy to
break accidentally on the boundary between "yellow, all red, minimum green" and preemption.
Next: rewrite the phase step in `control.c` to add `PH_PREEMPT_G`, grid rejoin and delayed
plan adoption.

## Block 3, before first twin run (~min 71)
Did: rewrote the phase step in `control.c`. I kept the startup flash/all-red/wait-align
branch and replaced the old `seq_step` call with an explicit chain using `was`:
- Added `green_start`, set whenever a new green begins (kept across G_MAIN->PREEMPT_G or
  G_CROSS->PREEMPT_G because the lamps stay green).
- `PH_WAIT_ALIGN`: adopts `next_plan` once and recomputes the grid, enters `PH_PREEMPT_G`
  if a preempt is pending, otherwise starts MAIN on the grid.
- `PH_PREEMPT_G`: holds the commanded green until `preempt_cmd` no longer equals
  `preempt_in` (RELEASE); then leaves after the green has lasted at least `CUT_GREEN_MS`
  (1300 ms >= R4's 1000 ms), starting yellow, and sets `rejoin = 1`.
- Normal phases: MAIN ends at `main_ms` (or earlier after 1300 ms if CROSS is preempted);
  CROSS ends at `cross_to_grid` (or after 1300 ms + pedestrian done if MAIN is preempted).
  Preempt enters `PH_PREEMPT_G` only after yellow/all-red and only when `ped == PED_NONE`,
  so a running pedestrian phase finishes first (R12).
- AR_MAIN and AR_CROSS go to `PH_WAIT_ALIGN` when `rejoin` is set, so after RELEASE the
  controller waits for the next grid and starts MAIN green on it (R12 back on grid).
- At the AR_CROSS boundary, if a new plan is pending, adopt it and go to `PH_WAIT_ALIGN` on
  the new grid (R11).
- Gate new pedestrian walks with `preempt_cmd < 0` and pass `preempt_in == 1 ? 1 : 0` to
  `seq_aspects` so `PH_PREEMPT_G` shows the commanded group.

Ran `check`: 10 cases, 0 failed; compiled cleanly.
Worries: a plan change arriving during preemption; whether waiting in AR_CROSS for the
pedestrian is still inside 2500 ms; clock jitter of 1 ms when `grid_at` happens to equal
`now`.
Expect: a twin run now should mostly pass levels 1-2 and show whether `plan-change` and
`preemption` work. I have not tested the twin at all yet, so I expect some failure.
Feeling: confidence 2/5, frustration 3/5 (the code is long and I changed many transitions
at once, risky).

Result: ran the twin (`run-twin`) on seed 1503899556. Every check passed, including the two
new ones: `plan-change` (new plan after 0.934 of the two cycles allowed) and `preemption`
(commanded green after 1102 ms, limit 2500; back on the grid after 0.516 of the two cycles
allowed). Score 39/39, 19/19 checks, host tests 85/85.
Feeling: confidence 5/5, frustration 1/5, relieved that the explicit phase chain held
together on the first run. The longest worries in my notes (pedestrian clearance during
preemption, plan adoption boundary) did not show up in this seed.
Next: session passed; write feedback.
BLOCK DONE
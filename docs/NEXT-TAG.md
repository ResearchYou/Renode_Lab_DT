# For the next UndaVerde image

Points the eighteen sessions of `uv20` left open (all passed, none took a hint). The two that could
fail a right firmware, `green-wave` stricter than R9 and a green cut at exactly 1000 ms, are
repaired in uv21 ([uv21-prediction.md](uv21-prediction.md)). These are wording.

## Statement, level 1

1. **How long PED red shows between two phases of one CROSS green** (five of six readers ask). R6
   says only "with PED red between them". The check cuts the log at the lamps
   (`ped_episodes` in [corridor.py](../trusted/model/corridor.py)), so any red that is really
   written to the pins separates two phases; the model's own controller waits 50 ms. Say: "one
   millisecond of PED red is enough; keep it short, both phases must end before MAIN turns green".
2. **Where a phase may end.** R6 says "over before MAIN turns green" and the interface text says
   `ped_mode` counts in `PH_Y_CROSS` and `PH_AR_CROSS`. Say in R6 that walk and clearance may run
   on through CROSS yellow and the all red after it.
3. **What level 1 does not use**: `preempt_group`, `PH_PREEMPT_G`, `PH_WAIT_ALIGN`, and the
   arguments `ped_clear_ms` of `seq_aspects` and `width_mm` of `seq_step`. Mark them "level 2" or
   "not used" in the header's comments.
4. `offset_for_travel` for a travel under 2 ms: give the value or leave the case out of the host test.
5. `clearance_ms` in one formula: `width_mm / 12`, rounded up. Three readers derived it from
   1.2 m/s and the tenfold clock and checked it against the example.
6. "Dark half": say that both pedestrian lamps are dark in it.

## Statement, level 2

1. **R5 against R9** (three of six). "There is no spare time in a cycle" reads as a ban on
   waiting for the grid, although a controller that is early must wait somewhere. Say which
   phases may stretch and by how much in one cycle (6 ms, R9), and that all red may be longer
   than 90 ms.
2. Define "slew" and "no reflection" in the glossary, and say whether the time in SYNC is that of
   the first byte sent or of the last one received.
3. The failure text of `green-wave` should name the controller that is late or early, and by how much.

## Statement, level 3

1. R4: say what the bench allows ("5 ms less, for the crystal and the loop's millisecond"), as R1 and R14 do.
2. R12 with a walk running: one line of time, PREEMPT MAIN during a walk (walk, clearance, CROSS yellow,
   all red, MAIN green), with the sum against 2500 ms. Three of six lost 12 to 25 minutes there.
3. R11: one example of a plan taken at a cycle boundary, and a sentence that from two cycles after PLAN on
   every check judges the new plan: a firmware that ignores PLAN fails most level 2 checks (one reader took
   that for a regression of their own).
4. PLAN with `cycle_ms - main_ms` under 800: the statement calls only `main_ms >= cycle_ms` invalid.
5. Say that a commanded CROSS green still shows a running pedestrian phase, and that `seq_aspects` hides it
   in `PH_PREEMPT_G`.
6. Glossary: grid, platoon, slew, holdover, payload, `u8`/`u16`/`u32`, `consume`.
7. The starter's `cross_to_grid` returns the shortest green when the next grid point is too near and is then
   off the grid for a cycle; one reader took it for a fault of the starter. Comment or change it.
8. `min-green` in the report: which phase, and whether a preemption or a plan change cut it.

## Harness

1. labkit 1.10.0 (this image is on 1.9.0) tells a loop that began late in the run. Its text says "the budget is
   three times the dearest accepted design"; here it is 1.5 times (230, 315 and 425 s against 167, 213 and
   288 s), on purpose: a `k_yield()` loop is told after four to seven minutes, not after fourteen. Move when
   the kit takes the factor from the scenario.
2. A loop that begins at 40 of 60 s is void each time on either kit: no finished slice is over the limit in total,
   and each awake slice costs less than half of the budget. The kit knows the last slice's own share (`busy_last`)
   and should judge by it.

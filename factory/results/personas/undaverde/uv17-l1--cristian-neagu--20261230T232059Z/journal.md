## Block 1, start (~min 0)

Skimmed problem.md and the starter headers. No time to reread, going straight for the pure functions since host-tests stops the run early if they fail (source: problem.md section 5).

Did: wrote `clearance_ms` = ceil(width/12) because 1.2 m/s at 10x bench clock gives width_mm/12 ms (source: problem.md section 3 plus the 9000 -> 750 example in test_pure.c). Wrote `offset_for_travel` (travel-2 mod cycle, 0 for 0), `corridor_phase` ((corridor-offset) mod cycle), `slew_ppm` (-200 per ms clamped ±600), `seq_step` with the six phases and consume on AR_MAIN->G_CROSS, and `seq_aspects` with lamp masks/flashing.

Ran `check`: 8 cases, 0 failed. Nice, pure functions green on the first shot.

Did not touch `control.c` yet, started to run out of typed-line allowance for this block.

Feeling: confidence 3/5, frustration 1/5. The pure stuff was easy pattern matching from the examples; the timing/lamps loop is the annoying part. Typing speed accounting surprised me (78 lines already).

Next: write `uv_control` with startup flash, cycle, and pedestrian handling.

## Block 2, run 1 (~min 69)

Did: wrote `uv_control`: 1 s of 50-on/50-off yellow startup flash, 500 ms all red, then the six-phase cycle from the plan. Pedestrian requests are counted from button rising edges with a 30 ms debounce, consumed at AR_MAIN -> G_CROSS, then 300 ms walk and flashing clearance. Sleeps until the next event, no clock polling (source: problem.md section 6 warning about polling).

Result run 1: 11/18. build/host/trusted/conflict/min-green/cycle/no-dark/run-completes green, but startup all-red lasted 2745 ms and order said all-red followed by MY, then pedestrian failed on presses that arrived right after another press. Got it: I forgot to call uv_lamps for the first MAIN green before the loop, so the whole first green showed all red (2745 = 500 + 1846 ms). Also two presses one second apart before the same CROSS green: the second waited a full extra cycle, past its one-cycle deadline.

Fix: set the initial G_MAIN lamps before the loop, and if the pedestrian phase finishes during CROSS green and another request is pending, start the next walk in the same CROSS green (if 300 + clearance still fits before MAIN green).

Expect run 2: startup and phase-order green, pedestrian should catch the queued press.

Feeling: confidence 4/5, frustration 2/5. Silly initial-lamp miss, and the typing allowance forced me to squash lines.

Result run 2: 15/18. Startup and phase-order are green now. Pedestrian failed with "3 walks for 4 presses" on every controller: two ped phases inside one CROSS green were shown with no PED red gap between them (I switched PED_CLEAR -> PED_WALK in the same loop iteration before writing lamps), so the grader merged them into one walk.

Fix: force a short PED red interval (1 ms via next_toggle) between back-to-back pedestrian phases in the same CROSS green.

Result run 3: 18/18, PASS. All checks green, pedestrian delay max 0.949 cycles, walk/clearance within a ms.

Feeling: confidence 5/5, frustration 1/5. Once I saw the missing uv_lamps before the loop and the missing red gap, it was quick. The line-count cap makes me write ugly squashed C and fixed edits are annoying, but the run report told me exactly what was wrong.

BLOCK DONE
# Journal of Ana Georgescu

## Block 1 (~min 0-26)
Read problem.md and the headers once. Implemented `clearance_ms`, `seq_step`, `seq_aspects`, `offset_for_travel`, `corridor_phase`, `slew_ppm`. Host `check`: 8 cases, 0 failed. Kept the level-2 phases harmless (preempt group selects green, WAIT_ALIGN all red). Next: control loop with startup flash, fixed cycle, and debounced button + ped scheduling. Note for mentors: the statement's own example 7200 mm -> 600 bench ms is consistent with width/12, but the phrase "1.2 m/s at 10x clock" needs reading twice. No hints used.

## Block 2, before run 1 (~min 60)
Wrote control.c: 1.5 s startup yellow flash (50/50), 0.5 s all red, absolute-scheduled six-phase cycle driven by seq_step, button edges debounced by 50 ms refractory on rising edges, pedestrian walk/clearance scheduled inside CROSS green and allowed to run through Y_CROSS/AR_CROSS but checked to end before MAIN green. Second request in the same CROSS green gets a 50 ms PED red gap. 10 ms max sleep slice to drain the button ring.
Expect: build and host tests pass; startup/conflict/phase/cycle likely green; pedestrian depends on how the grader presses and whether plans leave enough cross-green time for two phases.
Feeling: confidence 4/5, mild concern 2/5 about ped timing edge cases and the fast poll load.

## Block 2, after run 1
Result: PASS, 18/18 on the first run. Busy ~0.4%, startup 0.5 ms, yellow/all-red <1 ms late, cycle off 2.6 ms, pedestrian walk 0.12 ms / clearance 0.60 ms, all checks green.
Mentor note: the twin is consistent and the task is fair. The main transferable trap is the 10x bench clock and stepping the pedestrian phase through Y_CROSS/AR_CROSS to fit before MAIN green; the debounce rule needs a time-based refractory filter, not edge counting. Real head controllers would also need lamp-fault handling and conflict monitoring, which level 1 leaves for later levels. No hints needed.


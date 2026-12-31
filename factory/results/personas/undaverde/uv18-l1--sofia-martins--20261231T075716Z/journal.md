# Journal of Sofia Martins

## Block 1, start (~min 0)
Read the problem and the headers. I wrote down the crossing-time equation from the statement (source: problem.md section 3): street time = width_mm / (1.2 m/s), bench time is 10x faster, so clearance_ms = width_mm / 12, rounded up. Example 7200 mm -> 600 ms agrees. I implemented `clearance_ms`.

Some wording I had to read more than once:
- "bench milliseconds" is explained as 10x faster than the street, but I am still not sure what "the 10x clock" means physically; I trust the formula.
- "AR" is not spelled out; I inferred "all red" from the phase list in problem.md and rule R3.
- "host-tests" are the tests in firmware/tests, explained in section 5.
- `PH_PREEMPT_G` and `PH_WAIT_ALIGN` are not used at level 1, so I guessed all-red for WAIT_ALIGN and MAIN/CROSS green by `preempt_group` for PREEMPT_G.

I implemented `seq_aspects` from the lamp table in sections 3 and 4: cross phases keep MAIN red, PED_WALK lights PED green, PED_CLEAR lights PED green only when flash_on, flashing phases light both vehicle yellows and nothing else when flash_on. No lamp uses ped_clear_ms.
Feeling: confidence 3/5 on the pure functions, frustration 2/5 about the unexplained abbreviations. I have not compiled yet; I typed 51 lines this block, so I am over the 30-line pace and will stop here.

Next: implement `seq_step` and the plan functions, then run `check`.
BLOCK DONE

## Block 2, after check (~min 62)
Doing: implemented `seq_step` with the six phase durations from problem.md section 3 (main_ms, 300, 100, cross_ms, 300, 100), consume only on PH_AR_MAIN -> PH_G_CROSS with pending. Implemented the plan functions: offset = (travel - 2) mod cycle, corridor phase = (corridor - offset) mod cycle, slew = clamp(-200 * err, -600, +600).
Result: `check` printed "tests: 8 cases, 0 failed".
Feeling: confidence 4/5, relief. The modulo with uint64 for the "2 ms before" case where travel could be 0 was the only tricky part.
Next: write `uv_control` in firmware/src/control.c: start-up flash/all-red, then the fixed cycle, then the debounced pedestrian requests.
BLOCK DONE

## Block 3, writing control (~min 97)
Doing: started `uv_control`. Plan: start-up flash 1500 ms (30 half-intervals of 50 ms), all red 500 ms, first MAIN green at t0+2000. The main loop sleeps until the next phase end, walk end, clearance end or 50 ms flash edge, so it never polls the clock. Pending presses are counted from rising edges separated by more than 40 ms (bounce is at most 20 ms, contact stays closed 120 ms). Pedestrian walk is anchored at the start of CROSS green: walk 300 ms, then clearance_ms(width) flashing green dark first, then PED red.
Result: this block I only wrote the first half of control.c (53 lines); the event-handling tail is still missing, so it does not compile yet.
Feeling: confidence 3/5. I am worried whether the clearance always ends before MAIN green for every width/plan; I will check on the first run.
Next: finish the event handling in control.c and run the twin.
BLOCK DONE

## Block 4, before run 1 (~min 130)
Doing: finished `control.c`: after each sleep I drain the button queue, advance the walk/clear/flash state, then advance the six-phase cycle using the same durations as `seq_step`. The first MAIN green starts at t0+2000 ms; later ones at t0+2000+n*cycle_ms. A pending request is taken at PH_AR_MAIN -> PH_G_CROSS, starts the walk immediately, and clears before MAIN green is expected.
Expect: build and host-tests pass; start-up, phase-order, min-green, cycle-split and no-dark should pass. Pedestrian timing is the part I am least sure about, and a large width might push clearance past MAIN green.
Feeling: confidence 2/5 on the whole run, frustration 2/5 (the timing arithmetic has many absolute times).
Next: read the report.

## Block 4, before run 2
Result of run 1: 10/18. Build, pure functions (67/67), startup, conflict-free, no-dark and run-completes passed. Phase order, min-green, cycle-split and pedestrian failed. Diagnosis from the log: my `ph_end` update added the duration of the phase that had just ended instead of the next phase's duration; deadlines sometimes fell in the past and several phases were rendered at the same timestamp (yellow 2394 ms = main_ms of that seed). I fixed the increments: G_MAIN->Y_MAIN adds 300, G_CROSS->Y_CROSS adds 300, Y_MAIN/Y_CROSS->all-red add 100; AR_MAIN->G_CROSS adds cross_ms and AR_CROSS->G_MAIN resets from t_main += cycle_ms.
Expect: phase order, min-green, cycle-split pass. Pedestrian should now be served; width 9617 -> clearance ceil(9617/12)=802 ms, walk 300, cross=3962, so plenty of room before MAIN.
Feeling: confidence 4/5, frustration 2/5 that I did not catch the off-by-one phase duration before running.
Next: run the twin again.
BLOCK DONE

## Block 4, result of run 2
Result: 15/18. Phase order, min-green and cycle-split now pass (MAIN off 0.8 ms, cycle off 2.8 ms). Only pedestrian fails: on controllers 0, 1 and 3 there are "0 walks seen" for one press. Looking at console0.log, controller 0 had presses at 5.915, 21.738, 22.611 and 33.169 s, while walks began at 14.478, 24.0008, 33.5232 and 43.0456 s. Two presses arrived before the cross green at 23.994 s; I only serve one per cross green, so the second was served one cycle later, 10.9 s after the press (limit 9.52 s = one cycle).
Feeling: confidence 3/5, frustration 3/5. The math is right but the queue of two requests breaks my one-walk-per-cycle assumption.
Next: allow a second pedestrian phase later in the same CROSS green if there is still time for walk + clearance before MAIN, with a short PED red gap between phases.
BLOCK DONE

## Block 5, before run 3
Doing: after a clearance ends during PH_G_CROSS, if another request is pending and a new walk can start at clear_end+50 ms, still inside CROSS green, and its walk+clearance ends at least 20 ms before the next MAIN green, I schedule that second walk. The 50 ms gap shows PED red between the two phases. Added `next_walk` as an event the sleep loop waits for.
Expect: both clustered presses are served in the same CROSS green, so every press gets a walk within one cycle.
Feeling: confidence 4/5, still slightly unsure about the exact interpretation of "PED red shows between one phase and the next" (50 ms should be visible).
Next: run the twin.
BLOCK DONE

## Block 5, before run 4
Result of run 3: 15/18, only controller 2 failed one press at 23.042 s. Console2 shows presses at 13.237, 22.048, 23.047, 31.553, 40.645 s; the 22.048 and 23.047 presses happened during CROSS green but before I was checking for a pending request (I only looked at the start of CROSS green), so both waited until the next CROSS green at 30.269 s, and the second walk began 8.476 s after its press, 29 ms over the 8.447 s cycle.
Feeling: confidence 3/5, frustration 3/5. Close but the checker is strict about one cycle.
Doing: during PH_G_CROSS with no pedestrian phase, I now wake every 20 ms (sleeping, not polling the clock) to drain the button queue, and if a request is pending and walk+clearance still fits before MAIN with 20 ms to spare, I start the walk immediately in that same CROSS green. The existing clear-end scheduling still handles a second request that arrives during the first walk/clearance.
Expect: every press gets its walk well within one cycle.
Next: run the twin.
BLOCK DONE

## Block 5, result of run 4
Result: 18/18 PASS! All 11 checks passed. Walk after at most 0.397 cycles, walk off by 0.25 ms, clearance off by 0.60 ms; cycle off by 2.90 ms; MAIN green off by 0.94 ms.
Feeling: confidence 5/5, relief and quite happy that the timing model held once the phase-end arithmetic and pedestrian queue were right. My main lesson is that "within one cycle" is a strict deadline and requests arriving during a phase must be served in that phase when the plan leaves room.
BLOCK DONE
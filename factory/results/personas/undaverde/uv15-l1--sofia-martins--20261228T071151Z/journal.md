# Journal of Sofia Martins

## Block 1, start (~min 0)
I read problem.md, the two headers and the starter files. I am writing the equations before touching code.

- `clearance_ms`: street time = width_mm / 1200 m/s; in ms and with the bench 10x faster: t_bench = width_mm / 1200 * 1000 / 10 = width_mm / 12 ms, rounded up: `(width_mm + 11) / 12`. Check: 9000/12 = 750, matches test.
- `offset_for_travel`: 2 ms before travel, modulo cycle; 0 for travel=0: `(travel_ms + cycle_ms - 2) % cycle_ms`.
- `corridor_phase`: position relative to offset, wrap to 0..cycle-1: `((corridor_ms % cycle) + cycle - offset_ms % cycle) % cycle`. Check: (12345-1200) mod 6000 = 5145, matches.
- `slew_ppm`: -200 ppm per ms, clamp to [-600, 600]. I know ppm = parts per million.
- `seq_step`: durations: G_MAIN=p->main_ms, Y_MAIN=300, AR_MAIN=100, G_CROSS=p->cross_ms, Y_CROSS=300, AR_CROSS=100. `consume` only at AR_MAIN -> G_CROSS when pending=1.
- `seq_aspects`: three lamp groups. R7 says exactly one lamp per group except dark halves of startup and pedestrian clearance. Ambiguity: R1 says "pedestrian lamps dark" for the whole startup yellow flash, while R7 only exempts "dark halves". I will follow R1 literally (PED dark throughout startup flash) and note this. Also `ped_clear_ms` parameter seems unused by the mask itself, and what PH_FAIL_FLASH / PH_WAIT_ALIGN show is not defined in problem.md. I will guess fail flash = flashing yellows like startup, PREEMPT_G = green on selected group, WAIT_ALIGN = all red.

First I implement `plan.c` and `clearance_ms`, then the sequencer functions. Let me check typing budget as I go.

## Block 1, check (~min 31)
Doing: wrote plan.c (offset, corridor phase, slew), clearance_ms and seq_step.
Expect: all pure-function sample tests except the seq_aspects one pass; seq_aspects is still the all-red stub.
Result: 7/8 pass; only line 24 fails on seq_aspects. Good, the equations match the worked examples.
Feeling: confidence 3/5, frustration 1/5. The maths is clear; seq_aspects has the contradictory wording about pedestrian lamps during startup flash (R1 vs R7) and two phases not explained in the statement.
Next: write seq_aspects choosing masks that satisfy R2/R7 and R1 (ped dark in startup flash), then start the control loop next block.
Typing I used 47 lines this block, so the block charged 31.3 minutes. I should type more slowly next block.

BLOCK DONE

## Block 2, check (~min 52)
Doing: wrote seq_aspects. For PED_WALK I return PED_G; for PED_CLEAR I return PED_G only if flash_on else 0 (both ped lamps dark in the dark half, red off, as R6 says). Startup and fail flash return both vehicle yellows only when flash_on (ped dark, following R1). PREEMPT_G gives green to preempt_group, WAIT_ALIGN and ALLRED_START are all red. I left ped_clear_ms unused because the mask only depends on the current lit/dark half.
Expect: 8/8 sample tests pass.
Result: tests: 8 cases, 0 failed. Confidence 4/5.
Plan for control (written before coding): sleep on absolute deadlines measured on uv_now_ms(), never poll in a tight loop. Start-up: 1500 ms of 50/50 yellow flash, then 500 ms all red, so first MAIN green at t0+2000 ms. Cycle boundaries at cycle_start + {0, main, main+300, main+400, main+400+cross, main+700, main+cross+800}. During G_CROSS/Y_CROSS/AR_CROSS keep ped_mode: on entering G_CROSS, if pending>0 take one and start WALK at now; after 300 ms switch to CLEAR for clearance_ms(width), toggling every 50 ms with dark first; then PED_R. Button debounce: accept a level=1 edge only if at least 30 ms after the last accepted one, count pending requests. Sleep at most 100 ms at a time so the 64-edge button queue cannot overflow.
Next: write control.c.

## Block 3, partial control.c (~min 78)
Doing: wrote the debounce helper `drain_presses` (accepts level=1 only if >=30 ms since last accepted, increments pending), the start-up flashing loop (15 x 100 ms = 1500 ms, 50 lit / 50 dark), the 500 ms all-red pause and the absolute cycle boundary array b[0..6].
Expect: cannot compile yet, the inner phase loop is still missing.
Feeling: confidence 3/5. I worry about a press arriving while we sleep and about the pedestrian clearance running into MAIN green, but the boundaries let me check it mathematically: clearance <= cross_ms + 100 is needed.
Next: finish the inner phase loop next block, then run the twin for the first time.

BLOCK DONE

## Block 4, run 1 (~min 114)
Doing: finished the inner phase loop. Absolute boundaries b[0..6], window sleep capped at 100 ms to drain button edges, ped WALK for 300 ms then CLEAR for clearance_ms(width) toggled every 50 ms dark first, one pending request consumed on entering G_CROSS.
Expect: build succeeds, host-tests green, startup/conflict/order/min-green/cycle/no-dark probably green; pedestrian maybe red if my debounce or timing is wrong.
Result: 15/18 points, 10/11 checks pass. Only pedestrian fails: controller 1, flashing clearance lasted 412.0 ms instead of 931 +/- 10 ms (width 11164 mm) at 35.608 s. Cycle off only 2.4 ms, MAIN green 0.8 ms; all safety checks pass.
Why 412 ms: I re-checked my inner loop and found the bug. The condition to start a walk (`phase == 3 && ped == PED_NONE && pending > 0`) runs on every wake during G_CROSS, so a press that arrives in the middle of CROSS green starts a walk late in the cycle; its clearance then runs past the end of the AR_CROSS phase, and the outer loop resets ped to PED_NONE at the cycle boundary, cutting the flashing short. 412 = remaining time to cycle end after a 300 ms walk.
Fix: only start the walk at the beginning of G_CROSS (the seq_step/consume convention: take the request on the AR_MAIN -> G_CROSS step). I added `now < b[3] + 10` to the condition. Presses later in G_CROSS stay pending and start at the next G_CROSS, which is still less than one cycle after the press.
Feeling: confidence 4/5, frustration 2/5. I am realizing the ambiguous R6 wording ("begin during CROSS green") really means at the CROSS-green start, and the seq_step consume clue confirms it.
Next: run the twin again.

## Block 4, run 2 (~min 120)
Doing: restricted walk start to the first 10 ms of G_CROSS.
Expect: pedestrian should now last 300 +/- 15 walk and 931 +/- 10 flashing, each press served once within one cycle.
Result: 15/18 again, still only pedestrian fails, but different message now: 0 walks seen for presses at ~15-23 s on all four controllers (limit one within 9125 ms). I looked at the results.json console tail for controller 0 (cycle=9125, main=3055, cross=5270, width=11703): there are two presses at 21.449 s and 22.487 s in the same cycle before G_CROSS at 23.705 s, and another at 33.050 s. My code only consumed one pending request when entering G_CROSS and waited a whole cycle for the next one, so the second walk came 10.3 s later, more than one cycle. Ah: a queue of 2 presses must produce 2 pedestrian phases, and both can happen in the same CROSS green if there is time.
Feeling: confidence 3/5, frustration 3/5. I had not understood that several presses can queue in one cycle; R6 "exactly one for each press" now makes sense together with "A press during a walk or its clearance is a new request."
Next: allow starting a new pedestrian phase during G_CROSS whenever pending > 0 and a full walk+clearance fits before MAIN green (now + 300 + clear <= b[6]), with a brief PED red between phases. Also check that a walk started near the end of G_CROSS is not truncated.

BLOCK DONE

## Block 5, run 3 (~min 155)
Doing: changed the walk-start condition to run anywhere during G_CROSS while pending > 0, after 50 ms of PED red following a previous clearance, and only if now + 300 + clearance_ms <= b[6] so it cannot be cut off by MAIN green. Requests that do not fit stay pending for the next cycle.
Expect: two queued presses produce two walks in the same CROSS green; all pedestrian timings within tolerance.
Result: 18/18 points, 11/11 checks pass. Pedestrian: walk after at most 0.527 cycles (limit 1), walk off by 0.40 ms, clearance off by 0.40 ms. Cycle off by 1.91 ms, MAIN green off by 0.60 ms, min green 1874.4 ms. The simulation reached 60 s and all four controllers stayed conflict-free and no-dark.
Feeling: confidence 5/5, relief 4/5. The maths was not the hard part; the hard parts were the ambiguous wording of R6 ("begin during CROSS green", "exactly one for each press", "a press during a walk is a new request") and the unintended interaction between starting a walk mid-phase and the cycle boundary. The console log of the failing run was what let me find the two-presses-in-one-cycle case.
Next: session passed. I would write feedback about the unclear terms/phases (PH_FAIL_FLASH, PH_WAIT_ALIGN, ped_clear_ms) and the R6 wording.

BLOCK DONE


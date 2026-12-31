# Journal of Ioana Popescu

## Block 1, start (min 0)
Read problem.md from top to bottom, then the headers and the starter files. My partner is sick today so I am alone. The task is to fill in seq.c, plan.c and control.c for one intersection (level 1). I know C and bit masks from PCLP but CRC, RTOS and Renode are new to me (there is no CRC in level 1, good). Section 7 says to start with clearance_ms and seq_aspects, then the quick check. The mathematically easy part from the statement:
- clearance = width_mm / 12 bench ms, rounded up (7200 -> 600).
- offset = travel-2 mod cycle, 0 for 0.
- corridor_phase = (corridor - offset) mod cycle.
- slew = -200 * error clamped to +/-600.
Feeling: confidence 3/5, a bit anxious about the lamps and the flashing timing.
Next: write clearance_ms, seq_aspects and plan.c, then run the quick check.

## Block 1, check 1 (~min 35)
Doing: wrote clearance_ms, seq_aspects (all phases incl. the flashing/reempt ones from the header) and plan.c. I typed quite a lot (44 lines) so the block already costs 35 minutes, I must be more compact next time.
Expect: quick check compiles; seq_step tests still fail because placeholder.
Result: compiles. 6/8 cases pass: clearance, offset, corridor_phase, slew and seq_aspects green all pass. The two seq_step checks fail (line 21 and 22), normal because I have not written seq_step yet.
Feeling: confidence 3/5, relief that the pure arithmetic compiled first try. A bit worried about how many lamp combinations the hidden tests check.
Next: write seq_step at the start of the next block.

## Block 2, check 2 (~min 35)
Doing: wrote seq_step using the six phases from R3, main_ms/cross_ms from p, yellow 300, all red 100, and consume only on the successful AR_MAIN -> G_CROSS step when pending.
Expect: all 8 worked examples pass.
Result: all 8 quick-check cases pass (tests: 8 cases, 0 failed). Typed 17 lines, block costs 20 minutes.
Feeling: confidence 4/5, happy the pure part is green. Now the hard part is control.c and the real twin.

BLOCK DONE

## Block 3, run 1 (~min 55)
Doing: wrote uv_control for start-up (15 x 100 ms flash: 50 ms both yellows lit, 50 dark, then 500 ms all red) and the six-phase cycle with absolute sleep boundaries so the cycle does not drift. No pedestrian yet.
Expect: startup, conflict-free, phase order, min-green, cycle-split, no-dark and run-completes pass; pedestrian fails because I ignore the button.
Result: run 1 passed 10/11 checks, 15/18 points. MAIN green off by 1.2 ms, cycle off by 2.6 ms, all timing checks green. Only pedestrian fails: 0 walks for 4 presses on each controller (e.g. controller 0 pressed at 11.179, 20.804, 21.658, 39.218 s). Typed 29 lines, block cost 23.2 min.
Feeling: confidence 4/5, very relieved the whole cycle works. Pedestrian is the last piece and worth 3 points.
Next: debounce the button (bounces up to 20 ms, contact stays closed 120 ms), remember a pending request, and start PED_WALK during CROSS green; presses during walk/clearance are a new request.

## Block 4, run 2 (~min 78)
Doing: added drain_buttons() which counts a press on level 1 only if >50 ms after the previous accepted press (bounces last <=20 ms, contact stays closed 120 ms). A pending request is consumed at the start of CROSS green: PED_G steady 300 ms, then PED_CLEAR flashing dark first in 50 ms steps for clearance_ms(width), then PED red. Vehicle phases are computed from absolute time inside the CROSS window so yellow/all-red still happen on time if clearance overlaps them. Presses during walk/clearance stay pending for the next cycle.
Typing was 53 lines so I shortened it to exactly 50 lines (the allowance); check compiles and 8/8 pass.
Expect: pedestrian check now passes, score 18/18 if the walk fits before MAIN green.
Feeling: confidence 3/5; I am worried clearance + 300 might run past the yellow into all-red or even next MAIN green, but the report will tell.
Result: run 2 still 15/18. Pedestrian got closer: two controllers now give walks, but:
- controllers 1 and 2: flashing clearance lasted 949.6 ms where limit is 936 +/- 10 (width 11225) and 800.4 vs 769 +/- 10 (width 9217). My last 50 ms tick overshoots because I never clamp the tick to cs+300+clearance.
- controllers 0 and 3: 0 walks seen for one press (e.g. controller 0 press at 15.842 s, previous press at 14.898 s). Both presses happen in MAIN green before the same CROSS green; I only serve one walk per CROSS green, so the second is delayed until the next cycle (> 6401 ms). Looking at lamps0, walks at 10.729, 17.129, 23.528 s, but presses at 14.898 and 15.842 need two walks before 22.24 s.
Feeling: confidence 3/5, but the report is very clear. coșmar ul e că trebuie să servesc mai multe cereri în același CROSS green.
Next: clamp flash end, and support a queue of pending walks during CROSS green separated by PED red, while still fitting before MAIN green.

## Block 5, run 3 (~min 118)
Doing: replaced the single walk flag with k walks scheduled at CROSS green start (each 300 ms WALK + clearance_ms flashing), separated by 100 ms of PED red; k is limited by pending requests, start still inside CROSS green, and finish before MAIN green. Clamped the last flash tick to the exact walk end so clearance is not stretched to a 50 ms boundary. New presses during CROSS stay pending for the next cycle.
Typed 22 lines, block costs 20 minutes.
Expect: both issues fixed; pedestrian passes and score is 18/18.
Feeling: confidence 4/5, the schedule arithmetic is a bit dense but matches the logs from last run.
Result: run 3 PASSED 18/18, 11/11 checks, verdict=pass. Pedestrian: walk after at most 0.980 cycles, walk off by 0.40 ms, clearance off by 0.20 ms. Everything else stayed green (cycle off by 2.40 ms, MAIN green off by 0.80 ms).
Feeling: confidence 5/5, huge relief. The two 50-ms-clamped schedules and queueing the two close presses in one CROSS green were exactly what the report wanted. I understand the phase schedule and pedestrian clearance much better now for the exam.
Next: session complete; write feedback.

BLOCK DONE
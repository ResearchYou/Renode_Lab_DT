# Journal of Ioana Popescu

## Block 1, start (~min 2)
Read problem.md top to bottom once, then headers and starter. It says to write clearance_ms and seq_aspects first, then seq_step. I also filled plan.c because the formulas look easy (source: problem.md section 3). For clearance I used width_mm/12 rounded up because 1.2 m/s and 10x clock. Seq_aspects I guessed startup flash lits both yellows only, dark half all off. Let me run the quick check.
Result: 8 cases, 0 failed! But I typed 49 lines and the harness says this block costs 39.2 minutes of session time. Ugh, I should have split it and not rewritten so much at once. Feeling: relieved tests pass, anxiety 3/5 about losing time. Next: write uv_control startup and cycle in the next block, slowly.
BLOCK DONE

## Block 3, run 1 (~min 65)
Doing: running the twin on the current control loop, no code changes yet.
Expect: startup and basic cycle maybe pass; I am not sure about pedestrian timing or the no-dark rule during flashing.
Feeling: anxious 4/5, waiting for the report.
Result: 15/18, only pedestrian fails. All four controllers OK on startup, conflict, phase order, min green, cycle, no-dark. Pedestrian says 0 walks for press at 16.411 s on controller 0 (and 18.592 on ctrl 2, 19.622 on ctrl 3). I looked at results.json console: controller 0 has TWO presses in the same cycle (15.354 s and 16.407 s), and my code only took one pending request per CROSS green, so the second missed its one-cycle deadline. The `worst ped_delay 0.959`, walk_dev 0.4 ms shows the phase itself is timed right.
Feeling: frustrated 3/5 that I didn't think of two presses in one cycle, but relieved only ped fails.
Next: allow several back-to-back pedestrian phases in the same CROSS green if they still start during CROSS and finish before MAIN; check passes, then run twin again.
Result run 2: still pedestrian fails, now "3 walks for 4 presses" on controllers 0,1,3. Looked at console again: press at 37222 ms on controller 0 happens DURING CROSS green after I already decided no pending, and my next CROSS green would be after the 60 s end. So I need to schedule new requests during CROSS green immediately if they still fit (and chain after any current walk).
Feeling: annoyed 3/5, but the error message is clear now.
Next: schedule dynamically inside G_CROSS, run check and twin again.
Result run 3: still fail, "4 walks for 5 presses" on every controller. Looking at controller 0 console, presses 14048 and 15020 are both before the same CROSS green; my scheduler put two walks back-to-back with no PED red in between (first flashing green immediately into second steady green). I think the grader counts that as one walk because R6 says each phase ends with PED red. Adding a 50 ms PED-red gap between chained walk phases.
Feeling: tired 4/5, this is my 4th twin run this block, hope it's the last bug.
Next: run twin.
Result run 4: controllers 1,2,3 pass now; only controller 0 fails 3 walks for 4 presses. Console for c0 has two presses 16130 and 16953 before the same CROSS green. Found my bug: in sched() the while loop increments st by 300+gcl WITHOUT the 50 ms red gap, so those two pre-existing requests are still placed back-to-back and counted as one walk. Fixed the increment to add 50 too. Block already used 4 twin runs, so I stop here.
Feeling: confidence 4/5 this is the actual last bug.
BLOCK DONE

## Block 4, run 5 (~min 85)
Doing: running the twin after fixing the 50 ms gap in the back-to-back scheduling loop, no new edits.
Expect: all 11 checks pass, including pedestrian.
Feeling: hopeful 4/5, a bit nervous to see the verdict.
Next: if pass, write feedback.json; if not, read the controller log carefully.
Result: 18/18, all 11 checks pass! Pedestrian: walk after at most 0.599 cycles, walk off by 0.40 ms, clearance off by 0.40 ms. Done.
Feeling: very relieved, confidence 5/5. The hardest part was realizing multiple button presses in one cycle need separate phases with a red gap, and that I should not just look at checks but read the console logs.
BLOCK DONE

## Block 2, start (~min 39)
Doing: wrote uv_control with startup flash (24 toggles of 50 ms = 1200 ms), 500 ms all red, then the plan cycle using absolute start times b += cycle so it doesn't drift. Pedestrian: I scan button edges, debounce by ignoring rising edges within 25 ms, count pending, and start PED_WALK for 300 ms + flashing clearance at the start of CROSS green. I sleep in 100 ms pieces to drain the button buffer.
Expect: first try compiles; then twin run should show startup and cycle checks maybe pass, ped uncertain.
Feeling: nervous 3/5 because this is much more than the starter, and I typed long lines to save block time.
Next: run check to catch compiler errors.
Result: check compiles and 8/8 pure tests pass. Typing 32 lines cost 25.6 min, so the block is already used up. Feeling: okay but I keep spending over 20 min per block by typing too much at once.
Next: run-twin in the next block.
BLOCK DONE


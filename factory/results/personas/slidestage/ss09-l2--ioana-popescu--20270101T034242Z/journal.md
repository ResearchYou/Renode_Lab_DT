# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Doing: read problem.md top to bottom and the starter slidestage.c / ss_pure.c. Level 1 already works for one axis; I need two axes, homing, line moves, stop, and the slip fault.
What I understood: step = 83/8 um, targets absolute. Timer ISR makes pulses. Need new state for both axes and last step time for the 20 ms reversal pause. Homing is on switches with bounce and 5 ms debounce; slip is checked from the mark at step 578.
Feeling: confidence 2/5, anxious about the timing and the fault position. The pure functions look already done, I will not touch them yet.
Next: rewrite slidestage.c for two axes step by step, starting with state and homing, keeping level 1 moves working.
BLOCK DONE

## Block 2 (~min 20-40)
Doing: started rewriting the state in slidestage.c for both axes: pos[2], last direction/time for each axis, major/minor line-move state, braking and slip state, and a local isqrt for the braking speed.
Expect: nothing runs yet, old step/timer still refers to old names so build will be broken until I finish the rewrite.
Feeling: confidence 2/5, a bit worried I typed a lot; I should keep the next pieces smaller.
Next: replace step() and timer_isr() with the two-axis motion engine, then homing.
BLOCK DONE

## Block 3 (~min 43-70)
Doing: added do_step(axis,dir), current_speed() for the braking distance from the shape position, and start_braking() which makes a deceleration shape from the current speed down to 100 steps/s at 20000 steps/s^2.
Expect: still does not build, old step/timer_isr are untouched.
Feeling: confidence 2/5; the braking shape math made me think about the index inside ss_interval_us.
Next: write the new timer_isr with line stepping, mark check, stop and fault handling.
BLOCK DONE

## Block 3 continued / Block 4 (~min 43-75)
Doing: replaced step() and timer_isr() with the two-axis timer engine: major axis steps from its profile, minor axis steps stay on the line, stop and mark mismatch start braking with full deceleration, fault answer subtracts the slip found from the mark edge.
Expect: still old ss_move/ss_home below, so it will not build until I rewrite them.
Feeling: confidence 2/5, I typed too much in one go and should split the next edits.
Next: rewrite ss_move to set up major/minor axis, pause, and start the timer.
BLOCK DONE

## Block 4 (~min 63-83)
Doing: last block was rejected for typing too much, so I re-added the helpers in smaller pieces: do_step, cur_speed, start_braking, finish_move. The old timer_isr is still there and does not compile yet.
Expect: no run this block.
Feeling: confidence 2/5, frustrated with myself for rushing the typing counter.
Next: replace timer_isr with the two-axis engine.
BLOCK DONE

## Block 5 (~min 94-120)
Doing: replaced timer_isr with the two-axis engine: major step and minor step on the line, stop taken in the interrupt, mark compared to commanded x, braking on fault/stop, fault answer with corrected position.
Expect: still ss_move/ss_home old so no build yet.
Feeling: confidence 2/5; I keep worrying about the typing line count and trying to keep replacements small.
Next: rewrite ss_move for two axes with line setup, soft limits and reversal pause.
BLOCK DONE

## Block 6 (~min 130-155)
Doing: rewrote ss_move: check both soft limits, absolute step targets, zero move answers done without pulse, reversal pause from last_step for both axes, choose major/minor axis and shape, set DIR and ENABLE, load first interval and start TIM2.
Expect: still ss_home empty, so home fails but moves might work; no run until homing is in.
Feeling: confidence 2/5. The major-axis comparison was wrong at first and I fixed it to compare absolute deltas.
Next: write homing helpers and ss_home.
BLOCK DONE

## Block 7 (~min 165-190)
Doing: added homing helpers: busy wait_until using ss_now_us, wait_pause for the 20 ms reversal, home_begin/home_finish for pins, wait_pulse for a timed pulse, and ramp_down to decelerate from a speed to 100 steps/s.
Expect: still does not build because ss_home is empty? Actually now it should build, but homing does nothing; I have not run yet.
Feeling: confidence 2/5. Busy waiting is simple to write but I wonder if the run will be too slow in the emulator.
Next: write home_axis for fast approach, braking, back-off and slow debounced approach.
BLOCK DONE

## Block 8 (~min 192-215)
Doing: added home_drive(axis, dir, vmax, want_closed): ramps up to vmax, waits for the switch to close (fast approach) or for 20 steps open (back-off), then ramps down to 100 steps/s.
Expect: build should work after I fill ss_home; still no run.
Feeling: confidence 2/5. The back-off counts SS_BACKOFF_STEPS open steps, which is 20 (over 15).
Next: write home_axis using home_drive for fast and back-off, then the slow 100 steps/s approach with 5 ms debounce, and call both axes in ss_home.
BLOCK DONE

## Block 9 (~min 228-260)
Doing: finished home_axis (fast, back-off, slow with 5 ms debounce) and ss_home both axes. Ran `check`: 24/24 sample host tests passed. Ran `run-twin` (run 1): 27/35 points, 13/16 checks. Build, host-tests, trusted, run-completes, position, no-loss, enable, soft-limit, pause, deadline, home, path, slip all green.
Result: R1/R12 failed on request 27 (a STOP move answered fault instead of done) and R3 failed on request 2 fault position off by 1 step. From stage.log, request 27 crosses the reference mark from negative x with no slip, but my firmware saw the mark still open at step 578 and called a false fault; request 2 slip position is one step low. I think the mark pin read in the same interrupt right after the STEP write still gives the old value, one step late.
Feeling: confidence 3/5, actually quite happy that homing, path and slip mostly work; frustration 2/5 at the one-step timing detail.
Next: move the mark check to the top of timer_isr before the new step, so it sees the mark after the previous step, and rerun.
BLOCK DONE

## Block 10 (~min 257-280)
Doing: moved the mark check to the top of timer_isr. Run 2 still failed the same two checks; I realized the mark pin still reads one commanded step behind, so the check was comparing against pos[0] instead of pos[0] minus the last x direction. Added x_moved and compared the mark to the delayed position; slip on an opening edge also adds 1 because the mark opens below 578. Ran run-twin (run 3): 35/35 points, all 16 checks green.
Result: pass! R1, R3, R12 fixed; homing, path, stop and slip all pass. Total emulator time about 109 s, under the 430 s limit.
Feeling: confidence 5/5, very relieved. The one-step pin read lag was the thing that confused me most; once I saw the stage.log intervals I understood it.
Next: done.
BLOCK DONE
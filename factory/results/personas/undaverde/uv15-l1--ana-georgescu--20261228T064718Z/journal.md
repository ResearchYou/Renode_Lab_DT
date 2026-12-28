# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and headers once. The starter is a clean Zephyr-style harness; pure functions and control loop are stubs. Level 1 is local plan only, corridor bus unused.
Wrote clearance_ms (width_mm/12 rounded up), seq_step (300/100 fixed, plan greens, consume at AR_MAIN->G_CROSS), seq_aspects (all phases, ped walk/clear flashing), and plan.c arithmetic.
Note: width_mm unused in seq_step and ped_clear_ms unused in seq_aspects; the duration of the clearance is driven by control.c.
Expect: host sample tests pass.
Result: check passed, 8/8 sample cases, exit 0. No compiler issues. I'm already at ~21.8 min of typing cost (87/160 lines), so stopping here before writing control.c; next block I'll write the event-driven control loop (sleep until phase boundaries, 50 ms flash toggles, 100 ms button-drain wakes, debounce one press per closing).
Feeling: confidence 4/5, frustration 1/5. Pure functions were straightforward; the only ambiguity is PH_FAIL_FLASH/PREEMPT/WaitAlign masks not used at level 1.
Next: write uv_control.

## Block 2, start (~min 22)
Wrote uv_control: 1500 ms yellow flash (50 ms halves from absolute t0), 500 ms all-red, fixed absolute cycle schedule from first MAIN green; button edge debounce (arm on first high, rearm on low >=60 ms after press, so 20 ms close bounce is one press); pending served at AR_MAIN->G_CROSS with 300 ms walk then flashing clearance based on time; 100 ms max sleep to drain button edges.
Expect: builds and mostly/all checks pass. Concern: exact lamp timing under 1 ms sys tick and whether binding of lowest-numbered analog file matters (no analog here). Also check that ped clearance fits cross green per random plans.

Next: check then run-twin.
Result: check 8/8. run-twin: 15/18, 10/11 checks pass; all build/host/startup/conflict/order/min-green/cycle/no-dark pass (timing within 0.4-2 ms). Pedestrian fails: controller 0 width 9906, cycle 9262, main 2636, cross 5826; presses at 21.305 and 22.273 both during MAIN green. My loop consumes only one pending per CROSS green, so the 22.273 s press waits to the following cycle (32.822 s), 10.55 s > 9.262 s limit. Need to serve multiple pending requests back-to-back in the same CROSS green (and be allowed to start mid-CROSS if it still fits before MAIN green).
Feeling: confidence 4/5, frustration 2/5. The twin timing itself is clean; this is my queueing bug, not the hardware model. Real signal controllers would also need to bound the pedestrian queue.
Next: next block restructure pedestrian start so pending is consumed whenever PH_G_CROSS has room for 300+clearance before next MAIN green, including immediately after a clearance ends.

## Block 3, start (~min 59)
Moved pedestrian start out of the AR_MAIN->G_CROSS switch: at any loop tick in PH_G_CROSS with no active ped mode, if pending>0 and now+300+clearance <= cycle_start+cycle, consume one and start walk now (covers start of CROSS green, mid-green presses, and back-to-back after clearance).
Expect: failed controller 0 press at 22.273 s gets its own walk after the 21.305 s one, all within one cycle. Timing margins are huge (only cycle offset 2 ms/20, so fine).
Result: check 8/8; run-twin still 15/18. Pedestrian now "3 walks for 4 presses" on all four controllers. Controller 0 cfg width=7825 cycle=8028 main=2352 cross=4876; presses at 7.603, 18.561, 19.437, 38.780. The 18.561 and 19.437 presses both wait for CROSS green 20.808; my code runs walk, immediate clearance, then second walk with zero PED-red gap and the previous clearance ended lit so steady green merges (303 ms) with no red transition. Suspect grader only sees 3 walks because back-to-back walk isn't separated by PED red. Added 100 ms PED_GAP_MS (PED red) after clearance before another walk; pending still served in same CROSS green.
Feeling: confidence 4/5, frustration 2/5. Guessing at detector semantics a bit, but a red gap between pedestrian phases is also right for real hardware.
Next: run-twin.
Result: run-twin PASS, 18/18, 11/11 checks, 60 s emulated, 48 s CPU. Pedestrian: walk after at most 0.452 cycles, walk off 0.40 ms, clearance off 0.60 ms. Cycle off 2.20 ms, yellow/all-red all within 0.4 ms.
Feeling: confidence 5/5, satisfaction 4/5. Clean pass in 3 runs; the only real lesson was queueing multiple presses in one CROSS green and leaving a PED-red gap between phases.
Mentor notes: timing model is very forgiving (1 ms SysTick) but text is dense; students will stumble on (a) 10x bench clock in clearance_ms, (b) button bounce debounce without missing a new press during walk/clearance, (c) serving two presses in one cycle, (d) keeping absolute deadlines instead of accumulating sleeps. Twin hardware behaved consistently; no realism blockers seen in level 1.

BLOCK DONE

BLOCK DONE

BLOCK DONE


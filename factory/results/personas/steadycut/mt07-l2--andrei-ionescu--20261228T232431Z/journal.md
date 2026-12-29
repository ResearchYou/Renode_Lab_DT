# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Did: opened the starter, skimmed sc_pure.h/sc.h, then problem.md (it was the L2 stuff, okay). Ran the twin once on the untouched code just to see the harness. Build passed, host suite failed only on the two L2 stubs (limit_step + stalled) as expected. 19/23.
Feeling: fine, confident 4/5, slightly annoyed the "Run" button takes ~13s and that the terminal only takes run-twin/check.
Next: fill in sc_limit_step (positive ceiling vs negative floor) and sc_stalled with signed elapsed so out-of-order clock reads don't blow up. Then rewrite steadycut.c for the current limiter, stall/Hall trips, latch and restart.

## Block 1, before run 2 (~min 10)
Doing: implemented sc_limit_step: positive limit drops the bound by 40 on excess, rises by 2 below; negative limit (floor) rises by 40 when current is below the floor, falls by 2 above; clamped 0..1000. sc_stalled uses signed elapsed clamped at 0, compares > limit. In steadycut.c: added stall timeout 80 ms (trip off/latch via running=false), invalid Hall code in ISR trips and latches, current bounds with max/min phase current against +/-4000 mA, duty clamped between floor and ceiling. Restart on new command number resets bounds/pi.
Result of `check`: native sample tests 23 of 23 PASS (L1+L2 pure functions). That was clean, no warnings.
Now running the twin: expect host-tests green, simulation to run; watching for current limit timing (peak/over-current) and stall/hall trips/restrt. Typing says 91 lines, 26 min block cost. Annoying the pace charges extra, but okay.

## Block 1, after run 2 (~min 29)
Result: 21/30, 10/13 task checks. Host 23/23, idle 2% instructions, all trips/restart/stop/speed/overshoot pass. Fails:
- commutation: wrong pattern with bridge on 994 us (limit 200 us)
- peak-current: 12.945 A (limit 9.0)
- over-current-time: 24.18 ms > 20 ms in 100 ms
Analysis from motor.log: (1) tick read sc_hall() before irq_lock, so a Hall edge in between left the stale pair driven until next tick -> ~1 ms wrong pattern. Fix: read sc_hall() under irq_lock right before drive, validate there. (2) My limiter moved only 40 permille per ms from 1000; at start and during jam the current rang up to 12.9 A for ~10 ms. Fix: proportional step in sc_limit_step: drop by (excess/10 + 20) clipped to 400 permille, release by gap/200 + 5 (mirror for negative floor). Also at jam the PI climbed to full duty while stalled for 80 ms; faster limiter should hold current.
Feeling: confidence 4/5; these are concrete, not mysterious. Annoyed the terminal only accepts run-twin/check/hint/typing-left.
Next: run 3. Typing 103/140, 29.4 min block.

## Block 1, after run 3 (and before run 4, ~min 40)
Result: 27/30! commutation and peak-current green now (peak under 9). Only over-current-time red: 44.54 ms above rated in 100 ms. Looking at motor.log: limiter holds around 3.5-4.4 A and phase peek crosses 4.0 constantly while regulating to 4000 mA; also 4.3-4.4 peaks at commutation. Fix: target 3500 mA instead of 4000 in steadycut.c so the sawtooth stays under the 4.0 A line. Typing is 104/140 so this block is nearly full; this is run 4 of 4 in block 1.
Expect: overcurrent under 20 ms; check speed-band still green (steady current is ~2.3 A, limit only hits on transients).

## Block 1, after run 4 (~min 55)
Result: over-current-time PASS now (set LIMIT_MA 3500). But overshoot failed on this seed: 9.35% (limit 8%) on the -4000 raised command after load20. In motor.log the speed went to -459 rad/s for target -419. Cause: integral winds up while the current limiter holds duty below what the speed PI wants, because `held` only looked at 0..1000 saturation, not ceil_bound/floor_bound. Fix: also hold the integrator when err>0 and out>=ceil_bound, or err<0 and out<=floor_bound.
I edited speed_law with that anti-windup, but the twin refused: 4 runs already used in block 1. Leaving the edit in the tree for next block.
Feeling: confident 4/5; one check left and the cause is clear from the log.
Next (block 2): run the twin with the anti-windup change.

## Block 2, run 5 (~min 31-35)
Result: 30/30, all 15 checks PASS, 13/13 task checks. Anti-windup fixed overshoot; host 23/23, idle ~2%, all trips/restart/current checks green.
Feeling: good, 5/5 satisfaction, relieved the overshoot was just integrator windup against the current ceiling and not a tuning rabbit hole. Session done, passing.
BLOCK DONE
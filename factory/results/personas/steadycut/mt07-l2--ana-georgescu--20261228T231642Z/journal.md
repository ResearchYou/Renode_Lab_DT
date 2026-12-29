# Journal of Ana Georgescu

## Block 1, before run 1 (~min 0)
Read the statement and the level-1 sources once. The starter is a clean Zephyr app: 1 ms k_timer tick, Hall ISR commutates and updates edge period, PI speed law in the tick. L2 needs the two pure stubs (limiter step, stall predicate) plus: signed current limit on both polarities, over-current time budget, stall trip, invalid-Hall trip, latch until a new command, restart. Also noted the clock reorder caveat: tick can read now before the ISR stamps last_edge, so use signed time differences here.
Wrote sc_limit_step (compare signed ma with signed limit_ma, step 10, clamp 0..1000), sc_stalled (signed difference > limit), and guarded sc_rpm against a slightly negative since value.
In steadycut.c kept the L1 speed law, added an explicit current limiter with ceiling/floor bounds driven by the driven high-phase signed current, overcurrent ISR cuts the bridge immediately and ratchets the bound, hall invalid code trips in the ISR, stall >80 ms trips in the tick. Both trips clear on the next new nonzero command.
Host check is green, 23/23. Now run the twin once to see real plant currents and the check order.

## Block 1, after run 1 (seed 149097699)
Result: 27/30, 14/15 checks. Only commutation fails: wrong pattern 994 us vs 200 us. All L2 checks pass: peak 4.052 A, over-current time 780 us, stall trip 79.6 ms, hall trip 2 us, restart 375 us, speed band 9.8%, overshoot 2.2%.
Feeling: confidence 4/5, frustration 1/5. Everything else worked first try; the 994 us smells like one stale Hall code being written.
Diagnosis: in tick I read sc_hall() before taking irq_lock, then an ISR can update the code and I drive the old pair under the lock — a race. Fix: read sc_hall() inside irq_lock as the L1 code did.
Next: rerun.

## Block 1, after run 2 (seed 897293603) — solved
Result: 30/30, 15/15 checks, pass. Commutation is green after reading sc_hall() inside irq_lock; the rest stayed green on a new seed.
Feeling: confidence 5/5, frustration 1/5. Total two twin runs, no hints.
Mentor notes:
- The hard part for students is not the PI (given) but the two trips plus the latch/restart state machine: it is easy to clear the fault on every tick or restart without a new command.
- sc_limit_step's sign rule is subtle: signed ma vs signed limit_ma handles ceiling and floor with one rule; I would explain it with the braking-current case, not just the ceiling.
- The clock-reorder note is real and mostly affects sc_stalled/sc_rpm: unsigned now-last wraps to a huge number and falsely trips a stall or reports near-zero rpm. Signed compare fixes it.
- Realism: the over-current line behaves like a clean comparator (rises >4 A, falls back) and the plant stops all current when the bridge is open; my ISR chop works a bit too cleanly compared with real back-EMF through body diodes, but the Hall/6-step timing and braking-current need are convincing.
- Students will also hit the Hall/tick race I hit: reading sc_hall() outside irq_lock costs ~1 ms of wrong pattern and fails commutation.
BLOCK DONE


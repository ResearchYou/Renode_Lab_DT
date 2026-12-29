# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom. The level 1 code is already there; the two new pure functions
`sc_limit_step` and `sc_stalled` are empty stubs. I know C and & | shifts from PCLP, but I
never did CRC/current limiting before; the statement gives the rules for the limiter.
Doing: wrote `sc_limit_step` (ceiling for positive limit, floor for negative limit, +/-20
clamped 0..1000) and `sc_stalled` (signed difference so a future edge time doesn't wrap).
Expect: host tests for level 2 pass.
Result: `check` says 23 of 23 passed, including the four limiter cases and three stall cases.
Feeling: confidence 3/5, a little relieved. Still nu inteleg exactly how the current limit and
trips fit into steadycut.c, and I haven't touched the application yet.
Next: add current ceiling/floor, trips and restart in steadycut.c, then run the twin.
BLOCK DONE

## Block 2, before run 1 (~min 20)
Doing: read steadycut.c closely. Added signed time differences for the clock race from
problem.md "The clock in two contexts"; trip on invalid Hall code 0/7 in the ISR; stall trip
after 100 ms without edges using sc_stalled; latch `tripped` until a new nonzero command;
current limiter with ceiling/floor using the high phase current and sc_limit_step; reset
bounds on start/restart. I used 50 typed lines, so this block costs 40 minutes.
Expect: host tests still pass and the twin shows which of the new level 2 checks are red.
Feeling: confidence 2/5, nervous about current limit tuning and whether high_phase current
is the right one.
Result: run 1 passed everything except peak-current and over-current-time. Highest current
13.118 A and 83 ms above rated, both at the jam (4987 ms). Looking at motor.log, my duty only
drops by 20 permille per ms, so at the jam current climbs from 2.5 A to 13 A while I slowly
lower duty. Startup also peaks around 12.5 A. Need a much faster limiter step.
Feeling: confidence 3/5 — level 1 stuff and all trips/restart actually passed first try!
Next block: make sc_limit_step move faster (try 100 per ms) and rerun.
BLOCK DONE

## Block 3, before run 2 (~min 60)
Doing: changed only the limiter step in sc_limit_step from 20 to 100 per millisecond
(source: motor.log at the jam and my own calculation of how far the duty has to fall).
Expect: limiter clamps faster, peak under 9 A and over-rated time under 20 ms, maybe some
chatter on the load steps.
Feeling: confidence 3/5; wish I had a scope instead of reading B lines.
Result: run 2 still failed both current checks: peak 10.146 A at startup and 84.9 ms
above rated. Reading motor.log, peak went down but the limiter with step 100 chatters
between duty 100 and 500 and current stays around 4.5 A during startup and the 100 ms
before the stall trip. Also I saw the ceiling started at 1000, far above the current
duty, so at jam the first adjustment barely did anything.
Doing: replaced the two sc_limit_step calls in tick with a faster proportional cut when
iph > 3.5 A (and mirror for < -3.5 A), capping ceiling to current duty first; slow rise
20/ms near the limit and 100/ms when current is well below it. Threshold 3.5 A to keep
a margin below the 4 A rated current.
Expect: peak below 9 A, above-rated time short, speed still in band.
Feeling: confidence 3/5, a bit worried about changing my own controller instead of the
pure limiter, but the pure tests still call sc_limit_step and pass.
Result: run 3 passed peak-current! Over-current-time is close now: 26.22 ms over rated in
100 ms, limit 20 ms. I think my 3.5 A threshold still lets the small oscillation poke
above 4 A too long. Doing: lowered threshold from 3500 to 3200 mA and the fast-recovery
threshold from 2800 to 2500 in both signs.
Expect: oscillation stays below 4 A, over-current-time passes, speed still fine.
Result: run 4: peak-current and over-current-time both PASS now! But overshoot broke: 16.15 %
above a raised command. I bet the speed PI integral winds up while the current limiter
clamps duty below what the speed law asks for, then overshoots when the load drops
(source: plan.txt has a raised command at 2720 ms under load 32, then load drops at 3894).
Doing: tell the speed law to hold the integral when out is above ceiling or below
floor_bound, like the existing duty clamp hold.
Expect: overshoot goes back under 8 %, current checks stay green.
Result: run 5 PASSED everything, 30 of 30 points, 15 of 15 checks! Holding the speed
integral while the current limiter clamps fixed the overshoot. All checks green.
Feeling: confidence 5/5, very happy and relieved. I understand now why integrators
wind up during current limiting, which is probably an exam question too. Done!
BLOCK DONE


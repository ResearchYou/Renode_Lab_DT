# Journal of Cristian Neagu

## Block 1, start (~min 0-20)
Doing: skimmed the starter and problem once (source: problem.md "The pure functions", "The rules"). Pure functions look already done, leave them. Rewrote the timer core for two axes: major axis sets the pace, minor axis gets a pulse whenever the interpolated count crosses (source: problem.md R11 path formula). Added a braking shape built from ss_move_shape(2*n) running its down half for stop and slip (source: problem.md R12, R13 and "Free: whether stop and slip share one deceleration routine"). Slip check expects mark closed from step 578, waits up to 3 steps for home tolerance, learns slip from the commanded position when mark closes.
Expect: not running yet, ss_move and ss_home are still the old stub/empty, so build would fail or do nothing.
Feeling: confidence 3/5, frustration 1/5. It is 2 a.m., just typing the engine first, will wire the rest next block.
Next: replace ss_move with two-axis logic, then write blocking homing with slow 100 steps/s and 5 ms confirm.
BLOCK DONE

## Block 2 (~min 32-52)
Doing: replaced ss_move with target conversion on both axes, soft-limit refuse before any pulse, reversal pause across both axes, major/minor step counts fed to the timer engine. Added blocking homing helpers hstep and home_backoff: 20 ms pause on reversal, back off positive until switch open two samples plus 20 steps (source: problem.md R10 and "back-off").
Expect: build compiles now, but ss_home still empty so homing requests go unanswered and the run gives up; not worth a run yet.
Feeling: confidence 3/5, frustration 1/5. The timer ISR is getting long but I only care about green checks.
Next: fill ss_home with fast 500 steps/s ramp, brake, back-off, slow 100 steps/s with 7 ms confirm, then run-twin.
BLOCK DONE

## Block 3, run 1 (~min 59-79)
Doing: wrote home_axis: fast shape 12 steps ramping to 500 steps/s at cruise (2000 us interval), brake with the down half, back off positive 20 steps after open, slow negative at 10000 us with a 7000 us confirm for the 5 ms closed rule (source: problem.md R10, example E7). Removed the empty stub.
Expect: build passes, home maybe green, other level 2 checks hopefully mostly green.
Result: 37/37 on the first run! All checks PASS including home, path, stop, slip, idle.
Feeling: confidence 5/5, frustration 1/5. First try green, nice.
Next: done, write feedback.
BLOCK DONE
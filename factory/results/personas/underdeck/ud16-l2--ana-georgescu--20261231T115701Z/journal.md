# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, then health.h, health.c, control.c, fusion.c, hub.c and the sample suite.
Only health.c is mine. Spec is clear: new-sample pulse, stuck detector (4 repeats of the same value
with BARO_SEQ still advancing), missing detector (BARO_SEQ unchanged for >0.50 s), latch fault,
descent command in [-0.8,-0.2], touchdown only in FAILSAFE at z_est <= -0.015, latched.
Realism note: the "stuck" definition counts repeats, and the slow barometer gives 3 repeats
per value by design (hint from problem.md: 0.46 s pause, each value four times, not a fault).
Concern: control.c clamps failsafe vz to [-0.8,-0.2]; header default -0.40 plus the ~0.1 m/s
overshoot would touch down near 0.5 m/s (limit). I'll command -0.33 so real sink is ~0.33-0.43,
still arriving from 2 m at 52 s in ~6.3 s (< 60 s). Hidden suite only checks the range.

## Block 1, check 1 (~min 3)
Wrote health.c: new_baro_sample on seq change, stuck counter resets when value changes,
missing timer resets on new sample and latches fault when >0.50 s, descent -0.33 when fault,
touchdown latched only when in_failsafe && z_est <= -0.015.
Ran check: 15/15 sample tests PASS (39 typed lines).
Expect: both flights should fault in time, descend at ~0.33-0.43 m/s and land before 60 s.
Next: run twin.

## Block 1, run 1 (~min 7)
Result: 30/30, 16/16 checks, first try. Faults at 46.020 s (missing) and 46.724 s (stuck).
Detection: missing FAILSAFE_LAND 0.500 s after last sample; stuck 0.096 s after fault
(4 repeats x 20 ms = 80 ms + control write). Descent 0.32-0.35 m/s, touchdown 0.33-0.35 m/s,
landing 52.6-53.0 s, bounce 0. Host suite 48/48. I used -0.33 instead of header default -0.40
for touchdown margin; my worry about 0.5 m/s was real (at -0.40 real touchdown would sit near 0.42-0.50).
Mentor notes / realism:
- Starter control.c already works; the whole task is health.c (~80 lines). Good level-2 scope.
- The distinction between the slow barometer (4 identical values with BARO_SEQ advancing)
  and a stuck barometer (4 *more* repeats after the first read = 5 identical samples) hinges
  on an off-by-one in the wording "HEALTH_STUCK_SAMPLES (4) more times after it was first read".
  Students will likely trigger at same_count == 4 vs >= 4 differently; the slow barometer's
  4 deliveries would false-fault if someone counted the first sample. This is the main trap.
- Hidden host suite described "0.50 to 0.60 s" for missing fault while spec says >0.50 s;
  my first step over 0.50 is 0.502 s, consistent.
- Sampling/FAULT window: stuck detection is 80 ms (window 140 ms) which is fair; missing
  window 0.39-0.67 s around 0.50 s timeout is also fair given 2 ms loop.
- The fuse between "in_failsafe" and touchdown: health detects fault, control latches
  FAILSAFE next step, so touchdown can only be declared on a later step; fine.
- Touchdown threshold -0.015 m relies on z_est drifting slightly negative after ground
  contact because the rangefinder drops out below 50 mm; on real hardware baro/accel bias
  drift makes this fragile, worth explaining to students. Here bounce=0 and touchdown
  is clean.
- The problem statement's "overshoots the command by about 0.1 m/s" was conservative in
  this run (actual ~0.33 for command -0.33, overshoot only transient). Choosing -0.40
  would probably still pass touchdown here but leaves little margin.
- Total real session time: ~7 minutes of the 90. First-try pass for an expert is expected
  given the given control/fusion are tuned; students will spend most time on the stuck
  off-by-one and on descent-speed sizing.
BLOCK DONE


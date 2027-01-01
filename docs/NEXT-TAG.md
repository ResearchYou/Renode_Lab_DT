# For the image after ud20

From round `ud20-l1` (1 January 2027, six of six passed, two at the first judged run). No check changes.

1. **The sink speed.** Four of six sessions had the grader's host suite stop a controller whose sample suite was all green: it sank at 1.23 to 1.59 m/s
   after commanding 1.0 to 1.1 (limit 1.2). On the twin the same firmwares fail `rate-limits` too, so the verdicts are right, but each cost a run.
   The sample suite should have the step down of the grader's suite with its printed speed, and the sentence "the real speed
   overshoots the commanded one" a number: how much the given drone model overshoots with the reference's gains.
2. The struct: say that `control_state_t` has no field for an earlier mode or a ramp on purpose, and what its fields are for; say beside the modes that
   HOLD is never left for TAKEOFF and that FAILSAFE_LAND wins over both.
3. The words: RC, cascade, feed-forward, anti-windup, total variation.
4. The report: for a check that passes, the distance to its limit (3.464 of 3.5 looked like a clean pass).

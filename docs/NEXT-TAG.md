# For the image after ud20

From round `ud20-l1` (1 January 2027, six of six passed, two at the first judged run). No check changes. Level 2 is below.

1. **The sink speed.** Four of six sessions had the grader's host suite stop a controller whose sample suite was all green: it sank at 1.23 to 1.59 m/s
   after commanding 1.0 to 1.1 (limit 1.2). On the twin the same firmwares fail `rate-limits` too, so the verdicts are right, but each cost a run.
   The sample suite should have the step down of the grader's suite with its printed speed, and the sentence "the real speed
   overshoots the commanded one" a number: how much the given drone model overshoots with the reference's gains.
2. The struct: say that `control_state_t` has no field for an earlier mode or a ramp on purpose, and what its fields are for; say beside the modes that
   HOLD is never left for TAKEOFF and that FAILSAFE_LAND wins over both.
3. The words: RC, cascade, feed-forward, anti-windup, total variation.
4. The report: for a check that passes, the distance to its limit (3.464 of 3.5 looked like a clean pass).

From round `ud20-l2` (1 January 2027, six of six passed, three at the first judged run).

5. **A jump in the sample suite.** Five of six asked for it, and two stuck points are its absence: the jumped barometer is the hardest
   detector and the sample suite never jumps. Add a noisy jump up and down of 1.5 m.
6. **The slow barometer as it is.** Two sessions lost a run to a false alarm of their jump detector on values repeated four times, one of them
   with its own slow test green, because that test drew new noise for every call. The sample suite's slow case has to hold `baro_alt` for
   four calls with its noise, and include the 0.46 s pause.
7. The stuck rule in one form everywhere: "A, A, A, A is harmless, A, A, A, A, A is a fault" (statement, header, check name).
8. The host suite's line on a false alarm (`1 none`): which fault was reported, at which time, and the pattern that was fed.
9. The fault table gives "30.5 to 52" and "32 to 52": say in the column's head that one moment in this range is drawn for every run. One
   session took the first number for the time of the fault and planned for it.

From round `ud20-l3` (1 January 2027, six of six passed, one at the first judged run).

10. **The host suite refuses a right filter.** `rangefinder value 50 is used` and `… 4000 is used` call the filter once, straight after the
    calibration and with no prediction between, and ask that the altitude moves. A Kalman filter that starts with zero covariance (the drone stands
    on the platform, its altitude is known) has zero gain at that moment, so it takes the value and does not move. One session
    lost a run to this; the same firmware passes every flight check on the twin at every replayed seed. The check has to fly: one second of
    predictions at rest with the value every 40 ms, "used" when the altitude went at least half of the way to the value, "ignored" when it is
    where the same second without rangefinder values leaves it. Accepted rows: a filter with zero and one with a large first covariance.
    Rows that must fail: 49 accepted, 50 refused, 4000 refused, 4001 accepted, `0xFFFFFFFF` accepted.
11. The sample suite feeds the boundary values the same way, and prints the measured number on a red line (the grader's suite does, the
    sample suite says `FAIL` alone; one session tuned twice without a number).
12. **One zero.** Water surface and platform are both z = 0: say it beside the rangefinder's row. Two sessions were not sure.
13. `baro_offset` as an equation, `baro_alt - baro_offset = true altitude`, and that it has to be averaged: a single pair of samples keeps
    the noise of that pair (0.34 m) for the whole flight. Four sessions asked, one lost a run.
14. The spike of 25 m/s²: one session asked whether gravity is in it. It is the raw reading ("the accelerometer shows"); say "raw".
15. The words: process noise, Kalman gain; `*_SEQ` are sample counters; only `fusion.c` is to be written at level 3; the times in
    brackets in the table of checks are windows of the flight.

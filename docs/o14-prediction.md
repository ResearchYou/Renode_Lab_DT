# o14 prediction: two more native sets

Written before flying either new set (committed alone; the FIRST 11 re-flight of
`margins.py native 600 11 --add` started at 14:52 and is not one of these two).

The two new sets are drawn by `margins.py native 600 FIRST --add --workers 2`:

- FIRST **424242**
- FIRST **20261226**

Each is 600 random seed pairs (1200 flights), so together with FIRST 93000 and
FIRST 11 the native rows will carry 4 sets, 2400 evaluations (4800 flights).

## Expected three smallest margins over 2400 evaluations

The starting 1200-evaluation picture combines FIRST 93000 (`docs/margins.json`)
with the o13 trial FIRST 11 (`~/lab-scratch/o13/margins-native-first11.log`):

1. `hold-accuracy` mean altitude error in 25-26 s, max. Worst 0.1572 of 0.2 m
   (21.4 %) after FIRST 11, up from 0.1443 (27.8 %) at FIRST 93000. Doubling
   the flight count moved the worst by 0.0129 m. Expecting a similar or slightly
   smaller extreme-value step at the next two doublings, the worst of 2400
   evaluations should be about **0.166-0.175 m** (margin 12-17 %), so this row
   is expected to fail the 25 % test in the committed file. The 80,103-flight
   historical tail said the largest positive mean error in any window was 0.195
   m, so the tail is bounded near 0.2 m but not comfortably away from it.
2. `failsafe-landing` touchdown speed, max. Worst 0.3752 of 0.5 m/s (24.96 %,
   file margin rounds to 0.25) after FIRST 11, up from 0.369 (26.2 %) at FIRST
   93000. Extrapolating the 0.0062 m/s doubling step, expect **0.380-0.386 m/s**
   (margin 23-24 %), likely just under the 25 % line.
3. `baro-fault` time from the last sample of a missing barometer to
   FAILSAFE_LAND, max. Worst 0.5 of 0.67 s (25.4 %) in both sets: it is a
   timeout-driven, step-quantised delay, not a continuous draw, so expect the
   same **0.5 s** (25.4 %) unless a draw lands on a later control step; this
   row is expected to stay just above 25 %. The next continuous row is
   `rate-limits` largest climb speed: 1.8363 of 2.5 m/s (26.5 %) at FIRST 93000
   and 1.8276 at FIRST 11; expect the worst of 2400 to stay near **1.84-1.86
   m/s** (margin 25.5-26.5 %).

No change to a limit, draw, statement, EXPECTED or the reference is made by
this task; the two new sets are only additional samples from the same draw.
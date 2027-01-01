# Journal of Andrei Ionescu

## Block 1, start (min 0)
Read the starter code first: hub.c, control.c, health.c, then the headers. Only fusion.c is
empty. control.c and health.c look complete (failsafe, stuck detection, slew limit). Then
skimmed problem.md: write fusion.c, calibration + 2-state Kalman over z/vz, accel prediction,
baro with 20 ms delay (optional), rangefinder valid 50..4000 mm, learn baro_offset from range
when range fresh <= 0.06 s, freeze when out of range. Ignore baro after fault.
Wrote a first full fusion.c with calibration, predict, KF update, baro and range updates.
Feeling: confident 4/5, annoyed there is no ls/cat shell but the file tools are fine.
Ran check: 16/16 PASS on the sample suite on the first try. Good.
Before run-twin to see the two flights; I expect hold/payload/brownout and baro-fault checks
to be the interesting ones. Feeling: confident 4/5.

## Block 1, run 1 (min ~29)
Run-twin: build OK, 49/50 host checks pass. Failed: barometer altitude error above 5.5 m
RMS 0.2772 m (limit 0.10). Everything else not run. Sample suite passed so the hidden
suite flies low first (rangefinder valid) then high. My bug: I learned baro_offset from a
single noisy baro/range pair, so its 0.34 m noise got frozen into the offset and showed up
as a constant error at 6 m. Classic. Fix: low-pass the offset learning (alpha 0.02/sample).
Expect: hidden high-altitude RMS drops under 0.1 and flights run.
Feeling: annoyed at myself but confident 4/5. Next: run-twin again.

## Block 1, run 2 (min ~33)
Run-twin: 16/16 checks, 30/30 points, both flights pass. Stuck fault detected in 0.091 s,
missing in 0.500 s, landings at 51.4 s and 56.8 s, touchdown 0.345 m/s, all holds within a
few cm. Done in one block after fixing the offset low-pass.
Feeling: great 5/5, a bit surprised it all fell into place right after one bug fix.
Next: none, session finished.

BLOCK DONE
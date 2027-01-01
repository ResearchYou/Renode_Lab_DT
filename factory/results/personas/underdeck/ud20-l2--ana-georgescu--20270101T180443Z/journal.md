# Journal of Ana Georgescu

## Block 1, min 0-22 (~min 22)
Read problem.md and the three given modules once. Wrote health.c from scratch:
new-sample/seq tracking, stuck value (4 repeats = 5 equal), missing seq > 0.50 s,
jump detector as a 12-sample moving average of (baro_alt - z_est) with a 0.60 m
threshold, latched fault flags, altitude-dependent failsafe descent (-0.40 high,
-0.25 near the platform) and touchdown/disarm below -0.015 m in failsafe.
Native sample suite: 16/16 PASS (check-01). I did not add a noisy jump test to
the sample suite yet; the hidden suite has one, so the twin is the real test.
Expect: stuck/missing/jump all detected; jump within 0.50 s is the risky one.
Feeling: confidence 4/5. The jump detector's moving average can be pulled by
fusion before it crosses, and I want to see the real fault times in the report.

## Block 1, run 2 (~min 24)
Result run 1: 51/52 hidden host checks; slow-barometer four-repeat pattern
false-alarmed as a jump. Root cause: four identical baro_p values entered my
12-sample moving average as four "samples", so the noise average only had ~3
independent draws. Fix: only push a barometer value into the jump window when
it changes (repeats still count for the stuck detector). check 16/16.
Expect: slow pattern is clean, jump still caught (jump flight has no repeats).

## Block 1, run 2 result (~min 27)
All 30/30 points, 16/16 checks, flights pass. Host suite 52/52. Jump fault
detected 0.120 s after the jump (limit 0.50); stuck 0.091 s (limit 0.14);
missing 0.500 s after last sample (window 0.39-0.67). Landings at 55.4 s
(missing), 52.7 s (stuck), 50.0 s (jump), touchdown 0.26 m/s, no bounce.

Mentor notes / realism:
- The fault times are randomised well past 30.5 s on the stuck and jump
  flights (stuck 47.4 s, jump 35.3 s); students who hard-code the table times
  will be surprised. The missing flight's 49.7 s fault leaves only 10 s to
  land from 6 m, so the descent command cannot be a constant 0.26 m/s unless
  the height is checked; -0.40 m/s high and slowing below 0.5 m gives margin.
- The slow barometer's repeated values are the trap: treating every new
  BARO_SEQ as independent noise evidence in the jump detector gives false
  alarms. Skip repeated values in the averaging window.
- Real nRF/Zephyr note: sequencing a barometer by a value-repeat count is
  unusual; on real parts you would use the datasheet OSR/DRDY timing and a
  plausibility check against the rangefinder/IMU. Fine as a teaching lab.
Feeling: confidence 5/5, satisfied. Done.

BLOCK DONE


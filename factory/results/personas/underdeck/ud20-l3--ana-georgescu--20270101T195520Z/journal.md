# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once end to end, then the headers and starter sources (source: workspace files).
Plan: only fusion.c is mine; control.c and health.c are given. I will write a standard
2-state Kalman filter [z, vz]: accel prediction with calibrated bias, barometer update with
the 20 ms delay handled as H = [1, -T], rangefinder update with R = (10 mm)^2, baro offset
learned while the rangefinder is fresh. Calibration: mean accel minus 9.81, mean pressure.
Realism notes so far (for the mentor brief):
- Range-to-water is treated as altitude above the platform with no water/platform offset
  parameter; the brief never says the platform is at water level. In real hardware the
  rangefinder would be mounted above the take-off surface and have a fixed offset to calibrate.
- health.c's stuck detector needs 4 repeated new samples while the "slow, healthy" barometer
  delivers each value 4 times; that leaves only one sample of margin. On a real baro with
  1-sample resolution that would be a false-fault risk.
- "spike of more than 25 m/s^2" ignores magnitude, not sign; I filter on |acc| > 25 m/s^2.
Next: write fusion.c, then `check` on the sample suite.

## Block 1, check 1 (~min 4)
Doing: wrote fusion.c (Kalman [z,vz], acc noise 0.35 m/s^2, baro R=(0.36 m)^2 with
H=[1,-T], range R=(10 mm)^2, offset EMA 0.02, spike >25 m/s^2 coasted).
Expect: sample fusion/control/health checks pass.
Next: add my own landing-with-baro-off and range-edge tests to the sample suite.

## Block 1, run 1 (~min 6)
Result of check-01: all 16 sample checks PASS (source: logs/check-01.log), including
6 m baro RMS <= 0.10 m. Typing charge is 28.5 min for this block (114 lines) - I'll keep
edits small for the rest of the block.
Doing: first twin run with the new fusion.c untouched control/health.
Expect: host suite green, flights maybe pass or expose tuning/fault margins (baro-fault
timing, failsafe landing, hold accuracy, anti-windup).
Feeling: confidence 3/5, frustration 1/5. Looks clean on paper; the twin will tell.

## Block 1, run 1 result (~min 10)
Result: PASS 30/30, 16/16 checks, task 14/14 (source: logs/run-01.log, report.html).
Both flights land ~49.4 s, baro-fault at 0.087 s (stuck) and 0.500 s (missing), hold RMS
2-32 mm, touchdown 0.33-0.34 m/s, median LOOP latency 37 us. No hints needed.
Mentor notes (realism / what students will struggle with):
- No water/platform offset for the rangefinder; students must assume range_mm/1000 is
  altitude. Real deck-hung drones have a fixed offset to measure/calibrate.
- health.c stuck detector counts 4 repeated NEW values; the healthy slow baro repeats each
  value 4 times total (3 repeats). Only one sample of margin - fragile on real hardware.
- The brief says the spike is "more than 25 m/s^2" without saying whether that is raw
  specific force or deviation from 1 g; I used |acc| > 25 m/s^2 (raw).
- Baro faults actually happened randomly (magic-missing at 43.78 s, stuck 36.95 s) even
  though the table says 30.5-52 / 32-52; students reading the table literally may assume
  fixed fault times. Worth telling them the window is drawn per flight.
- Students will mostly struggle with the ridge between baro noise filtering (RMS <= 0.10 m
  at 6 m) and baro-off drift during failsafe (<= 0.10 m), and with the 20 ms baro delay
  during the 1.65 m/s climb contributing ~3 cm of altitude error.
- Everything in control.c/health.c was usable as given; the exercise is well-scoped to
  fusion.c. Realism of the plant and 500 Hz loop timing looks good for a teaching lab.
BLOCK DONE


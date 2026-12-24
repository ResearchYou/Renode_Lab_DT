# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, quad_hub.h, fusion.h, control.h, health.h, motors.h, hub.c and the sample test.
Ran `check` on the untouched starter: SUMMARY pass=4 fail=9.
Passing: disarmed 1000 us, pulse range/ramp, integrator no windup, no stuck fault on varying baro.
Failing: all 3 fusion calibration checks, TAKEOFF/vz_cmd, baro fault mode, constant disturbance, stuck baro, missing BARO_SEQ, touchdown.

Noted abbreviations/terms: IMU, ESC, LSB, RMS, NVIC, P0. Most are explained in the docs, but some wording is not:
- "Ignore impossible specific-force samples" (fusion_predict): no numeric limit is given for what is impossible.
- "While the rangefinder has been valid recently" (fusion_update_baro): "recently" has no number of seconds.
- "blend it into the state": no Kalman gains or noise values are given, so I have to choose them (maths I can reason about).

Equations I write before coding:
- accel bias: b = mean(acc_ms2) - g, with acc_ms2 = raw * 0.001 m/s^2.
- baro reference: p0 = mean(raw) * 0.0625 Pa.
- baro altitude: z_baro = (p0 - p_pa) / 11.9 m.
- range altitude: z_range = range_mm * 0.001 m.
- prediction: a = acc_ms2 - g - b; z += vz*dt + 0.5*a*dt^2; vz += a*dt.
- baro offset (from header): baro_alt - baro_offset = true z, so learn baro_offset toward (baro_alt - z).

Plan for this block: start TODO 1 with the calibration functions and finish_calibration, run `check`, stop there (typing budget).

## Block 1, after edit (~min 8)
Did: implemented fusion_calibrate_acc (sum raw*0.001), fusion_calibrate_baro (sum raw*0.0625), fusion_finish_calibration (mean acc - g -> bias_ms2; mean Pa -> p0_pa; zero z/vz/offset; covariance reset; counters cleared; calibrated=1). Also added `#include "quad_hub.h"` in fusion.c because the QUAD_* constants live there.
Result (check): PASS all 3 calibration checks, SUMMARY pass=7 fail=6 (was 4/9).
Feeling: confidence 3/5, frustration 1/5. The maths is straightforward once the units are written out.
Next: run the twin once on the starter+calibration to see the report baseline before writing the filter.

## Block 1, run 1 (~min 18)
Ran `run-twin`. Build PASS, native suite 15 passed / 16 failed (hidden has 31 checks), flight checks 5/14, score 7/28.
Trusted suite messages name three fusion failures: "rangefinder-blended altitude RMS below 5 cm", "barometer-only altitude RMS below 10 cm", "accel + range failsafe descent estimate accurate". So the hidden fusion tests check RMS accuracy, tighter than the sample suite.
Seed 751907855: bias=-0.230463, p0=99746.130, gust=0.943513, drop_mass=1.159575, battery=14.5425.

## Block 1, after predict (~min 30)
Did: implemented fusion_predict: a = acc*0.001 - g - bias; z += vz*dt + 0.5*a*dt^2; vz += a*dt; covariance propagated with F=[[1,dt],[0,1]] and small process noise q_v=0.0144*dt; z stored in z_hist circular buffer; range_recent_s aged. Chose to ignore samples outside -20000..30000 mm/s^2 by coasting with a=0 (the doc does not give a limit, I picked one).
Result: `check` still pass=7 fail=6 (sample suite does not test predict in isolation), compiles clean with -Werror.
Feeling: confidence 3/5, frustration 2/5. I am unsure what "impossible specific-force sample" boundary the hidden test uses; my threshold is a guess.
Next: write fusion_update_baro and fusion_update_range with the Kalman update and the delayed baro via z_hist.
BLOCK DONE

## Block 2, update_baro + update_range (~min 40)
Did: implemented both Kalman scalar updates.
- Baro: z_baro = (p0 - raw*0.0625)/11.9. If range_recent_s < 0.25 s, learn baro_offset += 0.05*(z_baro - z - baro_offset), frozen when range is old. Innovation uses z_hist at 10 steps back (the 20 ms delay). R_baro = 0.10 (I picked this; std ~0.32 m). If baro_enabled is false, return without blending (baro_updates stops).
- Range: reject INVALID and outside [50,4000] mm; z = mm*0.001; R_range = 1e-4; reset range_recent_s=0; range_updates++.
Fixed a covariance ordering bug: p11 must use p01 before p01 is updated.
Check: pass=7 fail=6, compiles clean.
Feeling: confidence 2/5, frustration 2/5. I cannot tell from the sample suite whether the filter RMS meets the hidden 5 cm / 10 cm tests, and I guessed R_baro and the "recent" 0.25 s.
Next: run the twin to see the hidden native fusion messages with the real filter.

## Block 2, run 2 (~min 50)
Ran `run-twin`. Hidden native fusion failures dropped from 3 to 1: rangefinder-blended RMS (<5 cm) and accel+range failsafe estimate now PASS. Still failing: test_fusion.c:138 "barometer-only altitude RMS below 10 cm".
Added a temporary debug simulation in firmware/tests/test_sample.c (baro noise 4 Pa, stationary) to print RMS: got 0.092 m, just over the limit. Tried q_v sigma 0.05 -> RMS 0.078 m; now trying sigma 0.02 (q_v=0.0004*dt). Used all 6 `check` calls this block.
Feeling: confidence 2/5, frustration 3/5. The sample check limit blocked me from seeing the new natively, so I use a twin run.

## Block 2, run 3 (~min 58)
Predict: with smaller accelerometer process noise the barometer-only RMS should drop under 0.10 m in the hidden test too.
Run: still failing test_fusion.c:138 "barometer-only altitude RMS below 10 cm" (passed=17 failed=14 unchanged).
Feeling: confidence 2/5, frustration 3/5. Changing the accelerometer process noise barely mattered, so the error is probably not noise filtering but the stored `baro_offset` learned while the range was valid: with alpha=0.05 and noisy baro it keeps ~5 cm error, which then remains frozen during the barometer-only high-altitude part. I will replace the fixed low-pass with a running average (use an unused count field after calibration) so the offset error shrinks with time, and restore q_v to the 0.05 m/s^2 value.
Next: implement running-average offset learning.
BLOCK DONE

## Block 3 (~min 99)
Did three things in one go because time is short:
1. Fusion: baro_offset now a running average over range-valid samples (using baro_calib_n reset in finish), frozen when range_recent_s >= 0.25 s; q_v restored to 0.0025*dt.
2. Control: mode machine DISARMED/TAKEOFF/HOLD/FAILSAFE/LANDED; outer P 1.1 m/s per m with vz_cmd clamped to -1.1..2.1; inner P 0.35, Ki 0.5, feed-forward 0.60, conditional anti-windup, throttle clamp 0..1, pulse 1000+1000*thr, rise slew 20 us per 2 ms step. HOLD when |setpoint-z|<0.15.
3. Health: stuck detector 4 equal new values, missing detector since_baro_s>0.50, latched fault/new_fault pulse, descent_vz=-0.40 while fault, touchdown latch when in_failsafe and z<=-0.015 with disarm.
Check: SUMMARY pass=13 fail=0 (all sample checks pass). Debug baro-only RMS 0.078 m.
Feeling: confidence 3/5, frustration 2/5. Sample suite green, now I need the twin report for the real flight and timing.
Next: run-twin.
Result: run-twin refused: typing the 132 changed lines took about 88 minutes and used the 81 minutes left in the session, so there was no time for a run.
Feeling: confidence 2/5, frustration 4/5. The code compiles and all 13 sample checks pass, but I could not see the full twin report after implementing control and health. I am unsure how the flight tuning performs on the actual plant, and I never got to check the failsafe landing plot.
BLOCK DONE


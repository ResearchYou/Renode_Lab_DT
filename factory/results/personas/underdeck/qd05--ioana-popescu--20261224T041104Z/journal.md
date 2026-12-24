# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once. A lot of new words (Kalman, anti-windup, complement...). I will take it section by section.
Looked at the headers and hub.c to see how the modules get called.
Ran `check` on the untouched starter: SUMMARY pass=4 fail=9. The 4 safety defaults pass, as the problem said.
Fusion calibration fails first. Feeling: 2/5 confident, 2/5 stressed (partner sick, alone).
Next: TODO 1 calibration functions (fusion_calibrate_acc, fusion_calibrate_baro, fusion_finish_calibration).

## Block 1, check 2 (~min 15)
Doing: implemented the three calibration functions in fusion.c. Accumulate acc ms2 and raw baro; on finish subtract gravity from mean acc and scale baro by 0.0625 (source: quad_hub.h scales and Glossary "Bias"). Reset z, vz, covariance, counters.
Expect: the 3 fusion calibration checks pass, total 7/13.
Result: SUMMARY pass=7 fail=6 exactly as expected; the calibration checks are green. The failures left are all control/health.
Feeling: confidence 3/5, a bit relieved the first section works. Still worried about the Kalman part and the controller, those are big words for me.
Next block: fusion_predict and fusion_update_baro / update_range.
## Block 2, before edit (~min 32)
Doing: fusion_predict and fusion_update_range. For predict I use a = acc*0.001 - 9.81 - bias and the standard 2x2 covariance propagation P = F P F^T + Q (source: fusion.h comment "Two-state Kalman filter", quad_hub.h scales and Glossary). I ignore absurd acc samples (|acc| > 100 m/s^2). For range I accept only 50..4000 mm, blend as position with a Kalman gain, reset range_recent_s and count range_updates.
Expect: sample suite still 7/13, no new sample test covers these, compile clean.
Feeling: 3/5. The Kalman equations are a bit scary but they are just 2x2 matrices.

## Block 2, after check (~min 45)
Result: compiles and the 7 previously passing checks still pass. No new PASS because the sample suite does not test predict/range directly.
Feeling: 2/5, little feedback; I hope the covariance math is right. The baro offset/delay part is still stub.
Next block: fusion_update_baro with the 10-step delay and baro_offset learning.

## Block 3, before edit (~min 64)
Doing: fusion_update_baro. Convert raw pressure to Pa with 0.0625, altitude with p0_pa and 11.9 Pa/m. While range_recent_s < 0.10 s learn baro_offset slowly toward baro_alt - z; otherwise freeze it. Use z_hist 10 steps back for the delayed measurement (fusion.h FUSION_BARO_DELAY_STEPS, Glossary "Barometer delay"). Blend only if baro_enabled.
Expect: compile clean, sample suite still 7/13.
Feeling: 3/5, the delay indexing is error-prone (hist_idx-1-10 mod 32).

## Block 3, after check (~min 78)
Result: compiles with -Werror, still SUMMARY pass=7 fail=6. No sample test exercises the baro blend directly, which frustrates me a little. TODO 1 is nominally complete.
Feeling: confidence 2/5 about fusion correctness without a direct test, frustration 2/5. I will trust the equations and see the UART/twin once control is done.
Next block: TODO 2 control.c, start with init/arming/mode and the rate limits, then the cascade.

## Block 4, before edit (~min 94)
Doing: control.c. Arming/mode first, then outer P loop (1.1 * alt error, clamp -1.1..2.4 m/s), inner P on vz error with feed-forward 0.5 and integral gain 0.6, conditional integration to stop wind-up, pulse 1000+1000*throttle with a 100 us/10 ms rise slew after ARM. Failsafe uses failsafe_vz clamped to -0.8..-0.2.
Expect: sample control checks mostly pass, constant-disturbance test hopefully passes too.
Feeling: 3/5, the numbers 1.1 and 1.65 in the sample test gave me the outer gain.

## Block 4, after check (~min 150)
Result: SUMMARY pass=10 fail=3! All the control and fusion-sample checks are green, including "altitude error goes to zero with a constant disturbance". Only the three health checks fail now.
Feeling: confidence 3/5, relief 4/5. Still need to see the real flight; the twin may say different.
Next block: health.c stuck/missing detector and touchdown, then run the twin.

## Block 5, before edit (~min 156)
Doing: health.c. Track new BARO_SEQ samples, count consecutive equal values (HEALTH_STUCK_SAMPLES), and a since_baro timer for missing >0.5 s; latch fault, new_fault only once, descent command -0.40 while fault; latch touchdown/disarm when in_failsafe and z_est <= -0.015.
Expect: all 13 sample checks pass. Then run the twin.
Feeling: 3/5, rushed on time.

## Block 5, after check (~min 180)
Result: sample suite SUMMARY pass=13 fail=0! All sample checks green. Tried to run-twin but the harness said my typing this block used the remaining session time and there was no time left for the run. So I never saw a real flight or the twin report.
Feeling: proud of the sample suite 13/13, frustration 4/5 that I ran out of time before a single twin run. Confidence 3/5 that the real flight works; the golden tests on the host say yes, but the physics and noise might find tuning problems.
BLOCK DONE


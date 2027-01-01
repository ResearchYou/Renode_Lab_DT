# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once top to bottom, then opened health.c, health.h, fusion.c and control.c. The header already has fields have_baro, last_baro_seq, last_baro_p, same_count, since_baro_s, baro_fault, touchdown and r[32]. Good, I can put the state there instead of statics.

Did: started with the "new sample" logic and the stuck and missing detectors in health_step. Stuck is 4 repeats after the first value (HEALTH_STUCK_SAMPLES), missing when BARO_SEQ stays the same for more than 0.50 s (HEALTH_MISSING_TIMEOUT_S). I left the jump detector, the altitude-dependent descent and touchdown for next blocks. For now descent_vz just uses HEALTH_FAILSAFE_DESCENT_VZ (-0.40).
Expect: it should compile; the health host test for missing/stuck should mostly work, but touchdown and the jump are not done yet.
Feeling: confidence 3/5, a bit anxious about the 0.50 s timeout vs the 0.46 s pause in the but the spec says 0.50 so I trust it. Also unsure how to do the jump without false alarms.
Next: run check to see compiler errors, then add descent/touchdown, then think about the jump filter.

## Block 2, check (~min 25)
Did: added touchdown (only when in_failsafe and z_est <= -0.015, latched) and a descent command that depends on altitude: -0.45 m/s above 1 m and -0.30 m/s below, so it does not hit the ground too fast but still gets down in time. Then added the jump detector: an exponential average of (baro_alt - z_est) over changed samples only (so the slow barometer's repeated values do not count four times), alpha 0.12, fault when the average goes past ±0.55 m. I did not have a jump test yet, the sample suite has none, I will add one.
Result: check compiled clean and all 16 sample tests PASS. The sample tests still do not test a jump, so this does not prove the jump detector yet.
Feeling: confidence 3/5, worried about checking the jump only by reasoning; 0.55 m may be wrong in the real flight when z_est follows the jumped barometer.
Next: add a noisy jump test (up and down) to test_sample.c and a healthy slow-barometer run, then run the twin.

## Block 3, check (~min 45)
Did: added sample_health_jump to test_sample.c. It feeds 6 s of noisy barometer (sigma 0.34 m, 50 Hz) and then a ±1.5 m jump, with z slowly pulled toward the barometer (gain 0.03 per sample) to imitate the fusion filter. Checks the jump is detected within 0.50 s and not before.
Result: compile clean, pass=18 fail=0, both jump up and jump down PASS.
Feeling: confidence 3/5. The test uses the same 6.0 m z both before and after, not the real flight with drift and range, so I still expect surprises. I am a bit nervous about pressing Run.
Next: add the 60 s healthy noisy + slow barometer no-fault check quickly, or just run the twin to see the real flights. I think run the twin now.
BLOCK DONE

## Block 4, before run 1 (~min 64)
Did: nothing new in code. Host suite passes all 18 of my sample tests including jump. Pressing Run for the first time to see the full report.
Expect: health tests should be green, but I expect the real flight checks (landing time, baro-fault timing, false alarms) might fail because my jump threshold was only tuned on my simple synthetic test.
Feeling: confidence 2/5, anxious, hands off the keyboard.
Result: ALL 16 checks PASS, 30/30 points, 14/14 task checks. Stuck fault at 35.674 s detected in 0.086 s, missing at 38.820 s detected 0.500 s later, jump at 39.820 s detected in 0.060 s. Landings at 49.4, 48.4 and 47.6 s, touchdown speed about 0.30 m/s, no bounce. The host suite had 52 of 52 checks pass. I cannot believe it passed on the first run after I was so nervous about the jump threshold.
Feeling: relief 5/5, confidence 4/5. Very happy and a little suspicious that I got lucky with threshold 0.55 and the drift, but the grader's own checks passed.
Next: nothing left to fix; write feedback.
BLOCK DONE
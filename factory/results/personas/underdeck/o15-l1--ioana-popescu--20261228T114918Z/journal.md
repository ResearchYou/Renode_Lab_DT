# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once from top to bottom, then looked at firmware/src/control.c, control.h, health.c and the sample tests. So this is altitude hold: I only write control.c. There are modes (DISARMED, TAKEOFF, HOLD, FAILSAFE_LAND, LANDED), an outer altitude->vertical speed loop and an inner vertical speed->throttle loop. The starter has empty control_step. I have never written a cascade controller before, but it sounds like two P loops one after the other. I also see sample tests in firmware/tests I can run with check.

Plan for this block: fill in the mode logic and a first version of the cascade (proportional terms, limits), compile with check, then add integral/anti-windup/ramp next.
Feeling: a bit nervous, confidence 2/5, frustration 1/5.

## Block 1, after check (~min 36)
Doing: wrote control_step with all five modes (source: problem.md "Your module" and starter comments). Outer loop: vz_cmd = setpoint - z, limited to +1.8 / -1.0 m/s (source: problem.md speed limits section says command less because real speed overshoots). Inner loop: throttle = 0.55 + 0.35*(vz_cmd - vz) + integral; integral += 0.8*err*dt. I added conditional integration when saturated (anti-windup, source: problem.md "Anti-windup") and a 20 us-per-step rise limit for the spin-up ramp (source: problem.md "Spin-up ramp", 100 us in 10 ms = 5 steps of 2 ms).
Expect: compiles, and the sample control tests including constant disturbance should pass because of the integral.
Result: check PASS 15 fail 0! Honestly I did not expect all 15 on the first try — I guessed the gains 0.35 and 0.8 and the 0.55 feed-forward. The 45 typed lines cost 36 minutes, more than the 20 I planned; need to be more careful with block length.
Feeling: confidence 3/5, frustration 1/5 (relieved, but the real twin is probably harder with noise and faults).
Next: run the twin on both flights next block and look at report.html measurement vs limits.
BLOCK DONE

## Block 2, before run 1 (~min 36)
Doing: no code change yet, running the twin to see the real flight checks.
Expect: sample tests passed, so I hope basics pass, but with bias, wind, brownout and barometer faults, I expect some accuracy or anti-windup check to fail.
Feeling: nervous, confidence 3/5, frustration 1/5.

## Block 2, after run 1 (~min 40)
Result: twin got past build but the grader's host suite failed 47/48: largest sink speed 1.204 m/s, limit 1.2. That is so close! My sink command was -1.0 and the real speed overshoots a little, exactly like the problem warned ("The real speed overshoots the commanded one, so command less").
Doing: changed the sink limit from -1.0 to -0.9. Expect under 1.2 now, though it may hurt step-response if I need to come down faster later.
Feeling: annoyed at 0.004 m/s, confidence 3/5, frustration 2/5.

## Block 2, after run 2 (~min 44)
Result: 15/16 checks pass, 27/30 points! Only anti-windup fails: flight 2 mean altitude error 31-32 s is -0.226 m (limit ±0.2). The report says flight 1 passes. Everything else — takeoff, step, hold, gust, payload, failsafe landing, timing, smoothness — is green with good margin. The drone is just still too low 3.5 s after the brownout ends.
Doing: made the outer loop stiffer: Kp_z from 1.0 to 1.5, and climb limit from 1.8 to 2.0 m/s (largest climb was 2.016, limit 2.5, so there is room; source: problem.md anti-windup check says the 3.5 s set how stiff the loop has to be).
Expect: recovers from the brownout faster, error in 31-32 s inside ±0.2; watch that climb speed stays under 2.5 and quiet windows do not get noisy.
Feeling: hopeful, confidence 4/5, frustration 1/5.

## Block 2, after run 3 (~min 48)
Result: ALL 16 checks pass, 30/30 points! Anti-windup now has mean altitude error 0.007 m in 31-32 s, overshoot 0.015 m. Takeoff and step even got faster, quiet windows still have RMS 0.004-0.025 m, climb speed 2.23 m/s under 2.5, throttle smoothness 0.95/1.02 under 3.5. The only thing to note is that each run draws new seeds — this run passed on seeds 1083797194 and 1083797196, so hopefully it is not luck. The margins look comfortable on almost everything.
Feeling: really relieved and a bit proud, confidence 5/5, frustration 1/5. I understand the cascade now: outer loop makes a speed request from height error, inner loop turns speed error into throttle, integral removes the hover-throttle offset, and conditional integration stops windup in the brownout.
BLOCK DONE
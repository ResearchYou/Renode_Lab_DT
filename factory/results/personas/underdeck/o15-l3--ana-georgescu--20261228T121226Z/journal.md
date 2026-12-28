# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the statement completely once, then skimmed hub.c/control.c/health.c and the headers. fusion.c is a stub; control and health look like a conventional cascade + health monitor (and I can edit them if the flights show otherwise). Note for later: the "slow barometer" duplicate/pause pattern is tuned to sit just under the stuck/missing thresholds (3 duplicates vs 4, 0.46 s vs 0.50 s), which is a plausible but very tight margin.
Plan: write fusion.c as a 2-state KF: calibration means, accel prediction with >25 m/s² spike rejection, rangefinder KF update with 10 mm noise, baro KF update with 4 Pa noise and learned baro_offset while range is fresh, baro disable latched.
Wrote fusion.c. Expect host sample suite to pass; twin run will show gains/health timing.
Result check: 15/15 sample pass, 48/48 graded host suite pass.
Result run-twin (seed 501216385): 15/16 checks, 29/30. Everything passes except actuator-smoothness: throttle total variation 4.82 (missing) / 5.04 (stuck) vs limit 3.5. Baro-only hold RMS 0.074 m in 12-14 s (limit 0.10) shows the altitude estimate is still too noisy; control amplifies it.
Also noticed: stuck fault detected at 0.093 s (limit 0.14) and missing at 0.500 s (limit 0.39-0.67) — health thresholds work but stuck margin is 47 ms; the slow-barometer duplicate bursts (4 values) leave only one sample of margin before the 5-sample stuck detector. Realism note: barometer delivering each sample 4x is a weird FIFO/burst artifact, not a realistic sensor failure mode.
Feeling: confidence 4/5, frustration 1/5. One tuning issue left.
Next: lower the Kalman process noise (ACC_SIGMA 0.10 -> 0.03) so baro noise is smoothed much harder; check sample suite still passes, then rerun twin.

## Block 2, start (~min 32)
Doing: lower ACC_SIGMA from 0.10 to 0.03 so the KF trusts the barometer much less per sample (more smoothing; time constant ~1.7 s). Accel prediction still carries fast transients, so climb/brownout response should be unaffected.
Expect: hold estimate noise drops, throttle variation under 3.5; sample/grader host suite still green.
Result check: 15/15 sample pass. Result run-twin (new seed 233054458): throttle fixed (2.34/2.53), host suite 48/48, but new seed exposed a fragility in the given failsafe loop: stuck flight FAILSAFE_LAND at 32.580 s, mean sink 0.197 m/s in 0.5-1.5 s (limit >=0.2) and slowest descent 0.191 m/s. Root cause I see: at fault entry the hover integrator may sit near +0.2, and with KP_V 0.35 the failsafe command -0.42 barely cuts throttle below a heavy/low-battery hover (hover throttle varies with mass/battery). A 1-cm/s miss is a real robustness bug, not just bad luck.
Doing: edited control.c failsafe path only: clamp positive integrator to 0.05 on entry to FAILSAFE and use KP_V_FAILSAFE=0.60 while in FAILSAFE. Normal hold gains unchanged.
Expect: prompt descent after fault (>0.3 m/s) and landing well under 0.8 m/s max, all other checks unchanged.
Result check: 15/15 sample pass. Result run-twin (seed 1794473597): 16/16 checks, 30/30, verdict pass. Stuck fault FAILSAFE at 0.080 s, mean sink 0.423 m/s; missing at 0.500 s, mean sink 0.427 m/s. Slowest descent 0.328 m/s, fastest 0.449 m/s, touchdown 0.347 m/s, bounce 0. Quiet throttle 2.40/2.38. Hold RMS 0.048/0.074 max, mean errors within 0.09 m. Host suite 48/48.
Remaining margins worth a mentor note: stuck detection 80-93 ms vs 140 ms limit, missing 0.500 s vs 0.390-0.670 s window; slow barometer bursts (4 duplicate values) are only one sample below the stuck detector threshold, so a student who lowers HEALTH_STUCK_SAMPLES to 3 gets false faults. The failsafe loop in the given starter had a seed-dependent margin (0.191 m/s slowest descent on one draw) tied to the hover integrator; that is a realism/robustness trap worth flagging in the lab docs.
Feeling: confidence 5/5, frustration 1/5. Done and passing all checks.

BLOCK DONE


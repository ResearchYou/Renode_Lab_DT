# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the whole problem statement once, then the headers, hub.c, fusion.c, health.c and the sample suite. Clear enough: I only write control.c; fusion and health are done.

First impressions / realism notes for the mentors:
- The plant model has a 40 ms motor lag and a nonlinear throttle->thrust curve (0.3m + 0.7m^2); hover throttle varies per flight, so an integrator is mandatory.
- health.c already implements the failsafe descent speeds (-0.42 high, -0.34 low) and expects the velocity loop to overshoot a new command by ~0.10 m/s; my inner loop should be stiff but not wildly so.
- The "barometer slow, pauses 0.46 s then repeats a value 4 times" is a trap for naive edge detection; health.c handles it (same_count requires 4 *new* values, missing timeout 0.5 s > 0.46 s). Good.
- Real hardware note: on a real nRF91/nRF52 the barometer at 50 Hz on a shared bus with a 0.5 s pause would also trip lots of watchdogs/I2C timeouts; here it is only the health timeout that matters. A stuck value for 4 samples at 50 Hz = 80 ms is a quick but plausible stuck-sensor detector.

Plan: write modes + pulses first, then cascade, limits, anti-windup, ramp. I wrote the full cascade in one pass (outer P 1.5 1/s, inner P 0.40, inner I 0.80, feed-forward 0.65, climb clamp 2.2 m/s, sink clamp -1.0 m/s, 20 ms low-pass on vz, conditional integration with integral trim clamped [-0.5, 0.35], 18 us/2 ms pulse rise ramp). Let me run `check` (sample host suite) before spending a twin run.

Expect: sample suite mostly green; maybe the one-step anti-windup check is sensitive to gains.
Feeling: confidence 3/5, frustration 1/5.
Result: 14/15. The anti-windup one-step check failed because my 20 ms low-pass on vz still remembered ~0.9 m/s of the old -1 m/s sink on the "error gone" step, so the P term alone clipped the throttle. Switched to using raw vz in the inner loop and a 6 ms low-pass on the throttle output instead. Re-ran check: 15/15 PASS.
Next: first twin run to see the flight checks and where the margins actually are.

## Block 1, run 1 (~min 15)
Doing: first `run-twin` with outer P 1.5, inner P 0.40, inner I 0.80, FF 0.65, climb clamp 2.2 m/s, sink clamp -1.0 m/s, conditional integration, 6 ms throttle filter, 18 us/2 ms ramp.
Expect: all or nearly all checks green; I am unsure about gust/payload margins, brownout overshoot and actuator-smoothness TV.
Feeling: confidence 3/5, frustration 1/5.
Result: 16/16, 30/30 on the first twin run. Takeoff overshoot 0.002 m, step overshoot 0.027 m, gust peak 0.11 m, payload peak 0.06 m, brownout overshoot 0.04 m, quiet-window RMS <=0.032 m, throttle TV 0.75 (limit 3.5), loop median 33 us.
One margin is too thin for comfort: sink speed hit 1.197 m/s against the 1.2 m/s limit at 36.3 s (the 6.0->2.0 m setpoint drop), caused by the inner loop overshooting the -1.0 m/s sink clamp by ~0.2 m/s. Climb peaked at 2.337 vs 2.5 m/s. If there is a next block I would lower the sink clamp to -0.85 m/s (true sink ~1.05) and the climb clamp to 2.15 m/s for seed margin; everything else has huge headroom.
Realism notes for mentors: the plant model behaves plausibly (motor lag, nonlinear thrust, drag, brownout). The failsafe landing worked from the fused accel+range estimate alone, as on real hardware with a dead barometer. The slow-barometer "not a fault" trap is well designed; the 0.46 s pause sits right under the 0.50 s missing timeout (only 40 ms margin — good discussion point for students, since real baro drivers need a debounce just like this). The host suite failing my first cut on the one-step "error gone" check with a filtered vz was slightly artificial: a 20 ms estimator filter is realistic, and the test demanded the throttle leave saturation on the first 2 ms step; using raw vz + output filter was the easy workaround. The 20 s settled-altitude windows and the 3.5 TV budget are reasonable but the TV check rewards filtering, which is realistic.
Feeling: confidence 5/5, frustration 1/5 (only the 3 mm/s rate-limit margin bothers me).

BLOCK DONE
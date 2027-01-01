# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: fusion.c and health.c look finished, control.c is an empty stub. Then read problem.md. Hub.c already handles calibration, IRQ and calling order, so my job is purely control.c.
Plan: modes + ramp + cascade with a 0.55 feed-forward, P on altitude (1.6), P+I on vertical speed (0.35 / 0.9), conditional anti-windup, climb command capped at 2.0 m/s and sink at -0.85 m/s. Wrote the whole thing in one go. Running the sample `check` first to see if it compiles and what the host suite says.
Result: all 16 native sample tests pass on the first try. Modes, ramp, no-windup and constant-disturbance all green.
Now running the twin to see the two simulated flights. Expect the hover integral and gains to need tuning, especially the brownout recovery and smoothness.
Result: 16/16 checks, 30/30 points, both flights pass on the first run. Takeoff 1.17 s, step rise 1.99 s, brownout overshoot 0.025 m, touchdown 0.34 m/s, throttle TV ~1.0 (limit 3.5), loop 36 us median. Honestly cleaner than most of the HAL flight code at work; the only thing I had to unlearn is that the outer/inner loop gains need to survive the 30 % brownout cap, and the conditional integration did that.
Feeling: confidence 5/5. Next: done, this was a one-shot.
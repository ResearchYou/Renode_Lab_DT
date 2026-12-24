# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Sat down, opened the firmware first: three stubs (fusion.c, control.c, health.c), hub.c already calls them at 500 Hz. Skimmed problem.md after. STM32 + some Kalman-ish altitude fusion, a cascade controller and a baro failsafe. No Zephyr devicetree stuff in the code I need to touch, good — I only write pure C in the three .c files. The headers are fixed, so keep state in their structs.

Plan: do fusion.c first (calibration, predict, baro/range updates), run the host `check` suite, then control.c and health.c in the next blocks. I'll write the whole fusion module in one go, as usual.

## Block 1, run check 1 (~min 12)
Doing: wrote all of fusion.c: bias/p0 calibration, 2-state predict with gravity+bias subtraction, baro update with 20 ms delay term H=[1,-delay], range update with R small, baro_offset learned only while range recent. Deliberately skipped reading hint 1; the starter builds anyway.
Expect: the three fusion sample checks pass, control/health still fail because stubs.
Result: pass=7 fail=6. Fusion checks (bias, p0, calibration at rest) all green. Control and health still red as expected.
Feeling: confidence 4/5, frustration 1/5. Fusion was straightforward once I mapped the Kalman matrices; I used the delay trick from the header, not sure it will be enough for the sensors' real noise but the sample suite likes it. Annoyed that I burned my typing budget for the block on fusion alone — the stubs are small but I wrote a lot of comments and helpers.
Next: control.c in the next block (arming, modes, cascade, anti-windup, slew limit), then health.c.

## Block 2, check 1-3 (~min 55)
Doing: wrote control.c in one shot: mode machine DISARMED→TAKEOFF→HOLD (band 0.10 m), baro fault latches FAILSAFE, touchdown latches LANDED, outer loop ALT_KP=1.1 with climb/sink limits 2.0/-1.0 m/s (matched the 1.65 m/s the sample expected), inner loop with hover feed-forward 0.5 and conditional-integration anti-windup, slew limit 100 us per 10 ms. First compile failed with -Werror on an unused variable (my own leftover), fixed. First run with VZ_KP=0.18 had the integrator not saturated in the sample's wind-up check, so I bumped VZ_KP to 0.32 so 0.5+0.32*1.65 > 1 and the conditional integration freezes; then constant-disturbance RMS check passed too.
Result: pass=10 fail=3. Only health checks fail now, as expected. The sample suite velocity/altitude checks all green.
Feeling: confidence 4/5, frustration 2/5. I'm surprised the cascade gains worked on the first try on the constant-disturbance plant; the sample plant is a toy though, the real Renode plant with gust, drop and brownout will tell. Conditional integration feels right for industry, but I haven't tuned for the real battery sag yet.
Next: health.c (stuck/missing detector, latched fault, touchdown at -0.015 m), then run-twin to see the real flight.

## Block 3, check 1 (~min 73)
Doing: wrote health.c: stuck counter on equal new baro values (>=4), missing timeout 0.5 s on BARO_SEQ, latched fault with new_fault on first detection, descent_vz = -0.40 while fault, touchdown when in_failsafe and z<=-0.015, disarm latched.
Expect: sample suite 13/13. Then first run-twin with the whole thing.
Result: PASS 13 fail=0, exit 0. Good — now the real flight. I'm doing the twin run next; expect it to fly, maybe with tuning issues on gust/drop/brownout.

## Block 3, run-twin 1 (~min 78)
Result: 10/14 checks pass, 20/28 points. Failed: trusted host takeoff (1.5 m band within 3 s), real takeoff 4.383 s (limit 3.0), RMS 0.108 in 5-8 s (limit 0.10), gust recovery -0.158 m at 19.0 s (limit 0.15). Everything else — arm/ramp, 6 m step, payload drop, brownout overshoot, rate limits, baro fault in 60 ms, failsafe descent 0.39-0.42 m/s, touchdown 0.416 m/s, loop timing 99.995%, TV 0.74 — passed.
Diagnosis: hover feed-forward 0.50 is too low for the 14.6 V battery where the plant says hover is about 0.71. The output saturates at takeoff, so anti-windup freezes the integrator at zero and it has to wind up slowly after saturation clears. That is also why the gust recovery is sluggish at 19 s. Bumping FF to 0.68 and Ki 0.15→0.30, Kp 0.32→0.40.
Feeling: confidence 4/5, frustration 2/5. First real flight got 10/14 — not bad for an untuned cascade, and 60 ms baro fault detection. Still, my feed-forward was obviously a guess; in industry you measure hover throttle on the bench.
Next: rerun twin with the retuned gains.

## Block 3, run-twin 2 (before run)
Doing: control.c constants only: THROTTLE_FF 0.50→0.68, VZ_KI 0.15→0.30, VZ_KP 0.32→0.40.
Expect: takeoff within 2 s, RMS below 0.10, gust back inside 0.15 at 19 s; watch for overshoot on step and payload drop, and TV still under 3.5.

## Block 3, run-twin 2 result (~min 88)
Result: 13/14, 25/28! Trusted host 31/31, takeoff 2.486 s, RMS 0.019/0.062/0.038, gust deviation 0.086 m and error +0.038 at 19 s, drop 0.073 m, failsafe all green, TV 0.97. Only failure: brownout settled at 31.031 s vs limit 31.000 s — 31 milliseconds over! Same seed? No, new seed 1163355023.
Feeling: confidence 4/5, frustration 2/5. So close it almost feels like the grader is trolling me by 31 ms. Increasing Ki helped everything except the post-saturation settle; I need a bit more inner damping (higher Kp) to kill the post-brownout oscillation sooner.
Next: VZ_KP 0.40→0.50, VZ_KI 0.30→0.32 and rerun.

## Block 3, run-twin 3 (before run)
Doing: VZ_KP 0.40→0.50, VZ_KI 0.30→0.32 in control.c.
Expect: brownout settle comfortably before 31.0 s, overshoot still < 0.40, TV still well under 3.5.

## Block 3, run-twin 3 result (~min 96)
Result: 13/14 again, 25/28. Brownout settle is now 30.821 s (pass, overshoot -0.002 m), but raising Kp to 0.50 made the 6 m step less damped: settled 4.069 s after step and RMS 0.131 m in 12.0-14.0 s (fail). TV also went 0.97→1.22. So Kp 0.50 is too hot for the outer loop; Kp 0.40 with Ki 0.30 gave RMS 0.019/0.062/0.038.
Diagnosis: brownout recovery time is dominated by the 2.0 m/s climb-command ceiling while climbing back from the brownout sink, not by inner gains. Rate-limit allows climb below 2.5 m/s and we measured max 2.02-2.04 m/s actual, so I have ~0.45 m/s headroom to raise VZ_CMD_MAX to 2.2 and recover faster without touching the normal-flight damping that worked in run 2.
Next: revert VZ_KP to 0.40, VZ_KI to 0.30, set VZ_CMD_MAX 2.2, rerun.

BLOCK DONE

## Block 4, run-twin 4 (before run)
Doing: control.c: VZ_KP back to 0.40, VZ_KI back to 0.30, VZ_CMD_MAX 2.0→2.2 m/s (rate check limit 2.5, observed actual ~2.04 before).
Expect: normal-flight RMS back to ~0.02-0.06, step settles ~3.8 s, brownout recovery faster than 30.821 s, max climb ~2.2 m/s still below 2.5, TV ~1.0.

## Block 4, run-twin 4 result (~min 108)
Result: 14/14 checks, 28/28 points, task 9/9, exit 0! Seed 1197336333. Native 31/31. Takeoff 2.462 s, step rise 2.191 s and settled 11.798 s, RMS 0.023/0.094/0.080, gust deviation 0.163 m, drop 0.052 m, brownout settled 30.956 s (44 ms margin), max climb 2.219 m/s (limit 2.5), max sink 1.081 m/s (limit 1.2), failsafe at 38.060 s, descent 0.399-0.417 m/s, touchdown 0.407 m/s, TV 0.961.
Feeling: confidence 5/5, frustration 1/5. Took 4 twin runs and 0 hints. The margins are thinner than I'd like on the brownout settle (44 ms) and the 12-14 s RMS (0.094 vs 0.10) because the seed is redrawn every run, but it passes the full scripted flight, 50 s, all sensors and modes. If I had more time I'd log the plant truth and tune the outer loop damping/feed-forward schedule, and add a proper baro-offset drift test.
Next: stop here — acceptance is green. Would be nice to show the team lead the failsafe numbers.

BLOCK DONE
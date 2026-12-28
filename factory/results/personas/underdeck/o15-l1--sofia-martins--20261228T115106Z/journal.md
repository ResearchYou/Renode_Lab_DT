# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md once, carefully. I am writing down the maths before coding (as usual).
Terms I had to look up in the "Words" table: bias, failsafe, integral, RMS, saturation,
windup, feed-forward, set point. Good, all explained there. Words NOT explained in the
table: "brownout" (I think it means a moment when the motors cannot get full thrust),
"downdraft" (I guess a downward wind), "buoy" (a floating sensor), "baro-fault",
"rangefinder". I will assume brownout = motors limited to 30 % for 1.5 s, as stated in
the flight table.

Equations for the cascade (control theory from my courses):
- Outer loop: e_z = z_sp - z;   vz_cmd = Kp_z * e_z, clamped to [-0.85, +1.8] m/s
  (limits are 2.5 up and 1.2 down, and the statement says the real speed overshoots
  the commanded one, so I leave margin).
- Inner loop: e_v = vz_cmd - vz;
  throttle = FF + Kp_v * e_v + integral;
  integral += Ki_v * e_v * dt.
  Plant (from tests/test_sample.c): motor lag 40 ms, thrust ~ 22 m/s^2 per unit
  throttle around hover. Hover throttle is roughly 0.72 at 14.4 V / 1.4 kg and
  roughly 0.62 at 1.15 kg, so FF = 0.66 is a middle guess; the integral finds the rest.
- Anti-windup: freeze the integral when the throttle is saturated at 1 and e_v > 0
  (or at 0 and e_v < 0). That stops the integral growing during the brownout.
- Ramp: pulse[n] <= pulse[n-5] + 100 (5 steps of 2 ms = 10 ms), falls free.
- Modes: !armed -> DISARMED; touchdown -> LANDED (1000 us); baro_fault or already
  FAILSAFE -> FAILSAFE (vz_cmd = failsafe_vz clamped to [-0.8, -0.2]); armed and none
  of those -> TAKEOFF, then HOLD once |z - z_sp| <= 0.05 m.

Next: write a first compact control.c (I only have ~60 typed lines of firmware budget
this block, so I will keep it tight), then use `check` on the sample suite.

## Block 1, check 1 (~min 12)
Did: wrote the compact control.c with modes, clamped outer loop (Kp_z=1.5, limits
+1.8/-0.85), inner PI (FF=0.66, Kp_v=0.20, Ki_v=0.60), conditional anti-windup,
5-step pulse history for the 100 us/10 ms ramp.
Result: `check` failed to compile with -Werror=misleading-indentation because I put two
`if` statements on one line in three places. Fixed by splitting them.
Feeling: confidence 3/5, frustration 2/5 (my own fault for squeezing lines together).
`check` 2: all 15 sample tests PASS, including constant-disturbance error and no windup.
Feeling now 4/5. Next: first `run-twin` to see the twin report and the 16 real checks.

## Block 1, before run 1 (~min 18)
Doing: run the twin on the current controller.
Expect: many checks may still fail; I want to see settle time, overshoot, noise and
actuator smoothness numbers.
Result: ALL 16 checks PASS, 30/30 points, on the first twin run (seed 928035455/928035456).
Numbers: takeoff 0.97 s, step 10-90 % 2.00 s, overshoot 0.004-0.006 m, quiet RMS
0.003-0.019 m, gust deviation 0.08-0.15 m, buoy deviation 0.09-0.10 m, brownout
overshoot 0.048 m, max climb 2.24 m/s, max sink 1.08 m/s, stuck fault to FAILSAFE
0.091 s, missing fault 0.500 s after last sample, landing 48.1/48.6 s, touchdown
0.34 m/s, throttle total variation 0.56-0.59.
Feeling: confidence 5/5, very relieved. I did not expect the first tune to pass every
check; my equations worked out. I am still a little unsure whether a different random
seed (different mass/voltage/noise) would always pass, since the margins on the
brownout error (-0.041 m of ±0.20) and actuator smoothness (0.59 of 3.5) look fine,
and step rise time has 2 s of margin. The wording I found hardest was "brownout" and
"downdraft" (not in the Words table). BLOCK DONE


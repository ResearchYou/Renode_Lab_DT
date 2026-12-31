# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the headers. Wrote down the two-loop equations before coding (source: problem.md "Words" and "Your module"):
  outer: vz_cmd = clamp(Kp_z*(setpoint - z), -1.0, 2.1) m/s
  inner: u = u_ff + Kp_v*(vz_cmd - vz) + I,  I += Ki*(vz_cmd - vz)*dt
  pulse = 1000 + 1000*u, then limit pulse rise to 95 us per 10 ms.
I assume sign z up positive and vz up positive (source: problem.md hardware section "up is positive").
Words I did not find in the Words table: "brownout" (I guess a short power sag because the motors only give 30 % thrust, source: problem.md flight table line 29) and "downdraft" (I guess a downward air current from the train, source: flight table line 27). Also "feed-forward" is defined but no value is given; I guess a constant near hover, I picked 0.66 and the integral must fix the rest. "Hard allowance 60 lines" noted.
Doing: first version of control.c: modes first, then cascade with a speed integral frozen at saturation, speed limits and pulse ramp.
Result: `check` compiled cleanly and all 15 sample host tests PASS (including ramp and no-windup). I typed 57 lines so the block costs 38 min (over the 30-line pace, my mistake for writing the whole file at once).
Expect for twin: build/host checks green; unsure about hold accuracy, brownout recovery and actuator smoothness (my gains are guessed, not derived from the plant constants because the plant equations are only in the sample test).
Feeling: confidence 3/5, frustration 2/5 (the statement never gives nominal hover throttle or plant gains).
Result: run 1 PASSED all 16 checks, 30/30 points on both flights. Takeoff 1.08 s, step 1.8 s, hold RMS <=0.019 m, gust deviation 0.123 m, brownout overshoot 0.037 m, quiet throttle total variation 1.30, landings 48.3 s and 50.5 s. My guesses were lucky: FF=0.66, Kp_z=1.8, Kp_v=0.40, Ki_v=0.70, ramp 95 us/10 ms.
Feeling: relief and satisfaction 5/5. The maths-to-code link was clear once I wrote the two equations, but I relied on the sample test's plant model to pick numbers because the statement gives no gains; I would still not know how to tune this without that file.
BLOCK DONE


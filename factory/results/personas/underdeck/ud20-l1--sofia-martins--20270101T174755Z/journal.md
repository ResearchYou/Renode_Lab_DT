# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. Notes on wording:
- `RC_ARM`, `RC_ALT_MM`, `BARO_P`, `BARO_SEQ`, `IMU_SEQ`, `LOOP`, `MODE` are register names; the table explains them, but "RC" is never expanded (remote control?).
- "hard allowance", "twin", "brownout" explained in the Words table. "Spin-up ramp" = limit on how fast pulse may rise after ARM (100 us in 10 ms).
- "HOLD follows when z first comes within 0.05 m of the set point; it is for the pilot's display, the controller works the same in both" -> so once in HOLD I think it stays there (no switching back to TAKEOFF), until fault or touchdown. I will assume it latches.
- "baro_fault enters FAILSAFE_LAND, which stays until touchdown even if the flag goes away" -> latched. "touchdown enters LANDED: throttle 0 and 1000 us from that step on" -> latched.
- "An integral of the speed error removes it" -> the integrator belongs in the inner (speed) loop, integrating vz_cmd - vz.
Math plan (cascade):
  outer: vz_cmd = Kz * (setpoint - z), saturated to [-1.0, +2.0] m/s (less than the 1.2/2.5 limits because real speed overshoots).
  inner: throttle = FF + Kv * (vz_cmd - vz) + I, with I_dot = Ki * (vz_cmd - vz).
  Anti-windup: only integrate when not saturated, and clamp I. In brownout the motor is limited while my throttle command looks unsaturated, so a clamp is needed to stop windup.
  Ramp: limit pulse rise to 100 us * dt / 0.010 s per step (20 us at dt=2 ms).
First I will write the structure, modes and the cascade; then compile with `check`.

## Block 1, end (~min 20)
Doing: wrote the tuning constants (KZ=1.8, KV=0.25, KI=2.5, FF=0.60, speed limits +2.0/-1.0, integral clamp -0.35..+0.25) and a clamp helper in control.c. Kept the existing init/begin_flight.
Expect: nothing to run yet; next block writes the mode logic and the cascade in control_step.
Feeling: confidence 3/5, frustration 1/5. The control theory is clear; the long list of checks (rate limits, anti-windup, smoothness) makes me want to write carefully.
Next: rewrite control_step with modes, failsafe vz, cascade, anti-windup and ramp; then run `check`.
BLOCK DONE

## Block 2, end (~min 57)
Doing: wrote control_step: disarmed -> 1000 us; latched modes (first armed TAKEOFF, within 0.05 m HOLD, baro_fault FAILSAFE_LAND, touchdown LANDED); outer P KZ=1.8 clamped +2.0/-1.0 m/s; inner PI with FF=0.60, KV=0.25, KI=2.5; conditional integration + integral clamp; rise limited to 100 us per 10 ms.
Expect: sample tests pass; flight may need tuning of KZ/KV/KI or anti-windup.
Result: `check` compiled cleanly and SUMMARY pass=16 fail=0. I typed 55 lines so this block cost 36.7 min.
Feeling: confidence 4/5, frustration 1/5. Good that the sample suite is green, but the sample plant has ideal sensors and no brownout, so the flights will tell.
Next: run `run-twin` and read the report for the first flight.

## Block 3, run 1 (~min 57)
Doing: first `run-twin` with the cascade from block 2, no changes since `check` was 16/16.
Expect: should fly and maybe pass hold, but I am unsure about brownout overshoot and gust/payload deviation.
Result: host suite failed 1 of 50 checks: largest sink speed 1.591 m/s, limit 1.2 m/s. The 13 flight checks were not run. So the hidden host suite tests true sink speed, not just `vz_cmd`; my commanded -1.0 m/s overshoots a lot in its simple drone model.
Feeling: confidence 3/5, frustration 2/5. 49/50 host checks passing is encouraging, but I never saw this hidden test in the sample suite.
Next: change VZ_DOWN from -1.0 to -0.65 m/s and rerun.

## Block 3, run 2 (~min 61)
Doing: reduced the sink command limit VZ_DOWN to -0.65 m/s (the measured 1.591 for -1.0 suggests the true speed overshoots by about 60 %; -0.65 gives about 1.04 m/s, under 1.2).
Expect: host suite green and the two flights run.
Result: ALL 16 checks passed, 30/30 points. Host suite 50/50. Largest climb 2.352/2.370 m/s (limit 2.5), largest sink 0.971/1.042 m/s (limit 1.2), brownout overshoot 0.033 m, touchdown 0.330/0.334 m/s, quiet throttle TV 1.320/1.457 (limit 3.5). Seeds 490910801 and 490910802.
Feeling: confidence 5/5, frustration 1/5. Very relieved. The cascade and feed-forward worked first time once the sink limit was lowered; the only surprise was how much the true speed overshot the commanded speed (-1.0 gave 1.591 m/s).
Next: session passed; ready to fill feedback.json.
BLOCK DONE


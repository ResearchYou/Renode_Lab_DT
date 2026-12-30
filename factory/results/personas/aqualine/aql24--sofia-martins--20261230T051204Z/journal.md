# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading: read `problem/problem.md`, `renode/README.md`, `firmware/src/control.c`, `control.h`,
`registers.h`, `sched.h`, `actions.c` and `firmware/tests/test_control.c` closely.

Terms I did not know / checked in the glossary: VFD, HMI, PLC, RS-485, coil, holding register,
clearwell, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT, scripted, plant truth, `_x100`, `_x10`,
hysteresis, latch, interlock, integrator/saturation/anti-windup, fail-safe, mirror, heartbeat,
probe, retry chain, p95. ("PI" is not in the glossary but I know proportional-integral control
from my control course: Kp = 8 mL/h per mg/L, Ki = 12 mL/h per mg/L per s.)

Abbreviations in "The checks" that are NOT defined anywhere: `clt` ("true chlorine (`clt`)") and
`ds` ("the pump's dose (`ds`)"). I assume `clt` = the simulated true chlorine in mg/L and `ds` =
the dose setpoint actually applied by the dosing pump, in mL/h, since `dose-response` compares
`ds` to "just before 16 s". Also `F1`..`F16` are only defined in the fault table, fine.

Math written down before coding:
- Level: state bool pump_on, init false. valid & level < 1200 -> on; valid & level > 1800 ->
  off; invalid or between -> hold. Then if pump_valid && fault == 3 -> off. Output 70 % / 0 %.
- Chlorine PI: e = (80 - cl_x100)/100 mg/L; dt = (now - prev)/1e6 s; first valid call after any
  invalid interval: integral = 190, dt = 0. next = I + Ki*e*dt. Anti-windup: if next + Kp*e > 400
  and e > 0, next = I; if next + Kp*e < 0 and e < 0, next = I. I = clamp(next, 0, 400);
  dose = round(clamp(I + Kp*e, 0, 400)). Invalid -> 180 mL/h.
- Turbidity: valid & > 400 -> latched = true, reset calm timer. Latched & valid & < 200 runs a
  2.0 s timer; any reading >= 200 or invalid resets the timer; when timer reaches 2.0 s, latch
  released. Output valve_open = !latched. Note 400 exactly is "nothing" (F12).
- Alarms: start with sched_alarms() & ALARM_SCHED_MASK (bits 0,5,6). Bit 1 = latched; bit 2 =
  valid && > 2200; bit 3 = valid && < 800; bit 4 = cl_valid && (< 50 || > 100); bit 5 also if
  pump_valid && motor_fault != 0. Call sched_alarm_changed() only when word changes. State 2 if
  latched, else 3 if !cl_valid, else 1.

Plan: write the functions carefully in two blocks to stay near my typing pace (about 30 lines
per block). First `control_level` and `interlock_turbidity` plus the state in `control_init`,
then the rest next block.

## Block 1, after typing (~min 20)
Doing: implemented the pump state, hysteresis and overtemp stop in `control_level`, the storm
latch and 2 s calm timer in `interlock_turbidity`, and `interlock_storm` (return the latch).
Expect: those two sample tests pass; chlorine and alarms still fail because they are stubs.
Result: ran `check` — `test_modbus` all pass, `PASS test_control_level`,
`PASS test_interlock_turbidity`; the other 15 failures are all in the two remaining stub
functions, as expected.
Feeling: confidence 4/5, frustration 1/5. The wording was precise once I wrote the equations.
Next: implement `control_chlorine` (PI + anti-windup + fail-safe) and `alarms_update`.
BLOCK DONE

## Block 2, after typing (~min 53)
Doing: added the state for the PI (`have_prev`, `integral`, `prev_us`) and the alarm word
(`last_alarms`), reset in `control_init`; implemented `control_chlorine` exactly as the pseudocode
(including both anti-windup conditions before clamping the integrator) and `alarms_update` with
the sched bits ORed in, strict threshold comparisons, and `sched_alarm_changed()` on change.
Expect: all five sample tests pass.
Result: `check` reports `test_modbus: all pass`, all five `test_control` tests PASS.
Feeling: confidence 4/5, frustration 1/5. I used `outv + 0.5f` for rounding since doses are
non-negative; the worked example 192/194 matches the test, so the rounding looks right.
Next: run the twin once and read the report details carefully, especially `dose-antiwindup` and
the F16 first/second-reading check, which the sample tests do not cover.
BLOCK DONE

## Block 3, before run 1 (~min 53)
Doing: running the twin on the complete implementation to see which of the 30 checks pass.
Expect: the host tests passed; maybe timing/anti-windup/F16 details fail.
Result: run 1 passed all 30 checks (47/47 points, 12 of 12 beyond the starter). Level 994..1849 mm,
chlorine 89 % in band and settled at 0.80 mg/L, interlock closed 30 ms after the reading and
reopened at 28.17 s, failsafe/F16 doses matched 192 and 181/190 mL/h, anti-windup dose 34 mL/h.
Feeling: confidence 5/5, relief 5/5. I was surprised the first twin run passed everything; the
step-by-step equations and the sample tests helped. The check report names `clt` and `ds` without
ever explaining them (I assumed true chlorine and dose setpoint) — those should be in the glossary.
Session goal reached: passing the lab. BLOCK DONE
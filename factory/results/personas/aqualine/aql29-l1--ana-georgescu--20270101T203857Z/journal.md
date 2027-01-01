# Journal — Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely, registers.h, control.h, control.c, actions.c, sched.h and test_control.c.
Note: starter is a clean Modbus RTU master; only control.c stubs need filling. Realism: Modbus and
timing look textbook; the "virtual second = plant minute" scaling is a teaching abstraction, fine
for a hackathon. Noted that the specs are very explicit for a hackathon (formulas given), but good
for calibration.

Wrote all four functions in one pass:
- control_level: static pump_on, hysteresis <1200 on, >1800 off, invalid holds, overtemp forces off
  after the level decision (so fault clear needs a fresh <1200).
- control_chlorine: PI per spec, anti-windup on both rails, integrator reset to 190 on first valid
  call after invalid, fail-safe 180 when invalid, round half-up via floorf(x+0.5).
- interlock_turbidity: latched >400, calm timer needs >=2 s continuous valid <200.
- alarms_update: sched mask OR local bits, sched_alarm_changed on word change, state 2/3/1.
Imported <math.h> for floorf — check build flags allow libm on host and Zephyr.

Result: check green — all frame tests and all five control test groups pass.
Expect: twin passes all graded checks.

## Block 1, run 1 (~min 28)
Run-twin result: 47/47 points, 12/12 task checks pass, 30 s reached, busy 1.1 %.
Draw: seed 243604212, level0 1454 mm, storm 18.085 s, back readings 4.91 and 0.74 mg/L.
All checks green on the first run, including failsafe-dose, dose-antiwindup and
interlock-invalid. No hints needed.

Mentor notes for the hackathon:
- Starter is solid and the problem statement is unusually complete (formulas, exact
  anti-windup pseudo-code, round-half-up worked examples). Students who read carefully
  will pass; the main traps are (1) applying the overtemp stop before the level hysteresis
  so the fault "sticks" until a fresh <1200 mm, (2) the 2.00 NTU strictness and the 2 s
  calm timer resetting on invalid/equal readings, (3) the turbine/integrator reset after
  cl_valid drops, and (4) bit 5 ORing sched offline with motor_fault.
- Realism: the virtual-second/min compression and the clean periodic scenario are
  classroom simplifications (real VFD overtemp is not a single register, and real
  turbidity interlocks have debounce/sensor-fault handling). The Modbus timing, T3.5,
  CRC, retry and busy-exception behaviour are realistic. One nit: "round" in C needs
  half-away-from-zero; floorf(x+0.5) matches here, but the spec could name it.
- No scenario bugs found; everything matched the statement.

Feeling: confidence 5/5, frustration 1/5. Clean, fast solve.
Done — session complete.

BLOCK DONE
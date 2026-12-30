# Journal — Ana Georgescu

## Block 1, before run 1 (~min 6)
Read problem.md once, control.h/registers.h, actions.c, test_control.c.
Implemented all four stubs in firmware/src/control.c:
- level hysteresis with overtemp override, pump state static, starts off
- chlorine PI with base 190 on first valid call, anti-windup checks against
  next + Kp*error, output clamp/round, fail-safe 180 when invalid
- turbidity latch >4.00 NTU, reopen after 2 s continuously <2.00 NTU valid
- alarm word from sched bits + latched storm, level, Cl band, motor fault;
  state 2/3/1; sched_alarm_changed on change
`check`: test_modbus all pass, all 5 control sample tests pass.
Feeling: confident 4/5. Code is straightforward. One thing I already notice:
control_cycle runs after every reply including unit 2 polls, and integral dt
is wall time since last valid call — fine.
Expect: twin passes most checks; watch level-band (tank dynamics), chlorine
band during demand step, and F16 first-dose restart.
Next: run twin.

## Block 1, run 1 result (~min 29)
Result: 47/47 checks pass on first twin run. All controls, timing and safety
checks green. Draw: level0 1546, storm 17.357 s, back readings 0.41 / 0.11.
Notes for mentors / realism:
- Task is realistic in structure (hysteresis, PI with anti-windup, latch,
  alarm word) and the starter bus layer is clean. Students will mostly
  stumble on (a) the anti-windup test order (next + Kp*error), (b) resetting
  the integrator to 190 on first valid call after invalid, (c) the 2 s calm
  timer restarting on turb_valid false and on exactly 2.00 NTU, and
  (d) keeping sched_alarms bits 0/5/6 while adding bits 1-5.
- One realism quirk: `inputs.pump_valid`/`motor_fault` in actions.c persist
  across calls, while `inputs.level_mm` etc. are refreshed; also the first
  dose after the F2 outage at t=9.00 s was 55 mL/h briefly because the
  analyzer's last value before going silent was still used? Actually
  cl_valid goes false only after offline detection; a 0.7-1.0 s stale value
  window is what the check allows. On real hardware the PLC would mark the
  reading stale on the first missed poll. Worth explaining.
- Also `control_chlorine` integral dt is called on every reply, but
  cl_last_valid_us only updates on valid calls, which is correct and
  worth a hint topic.
- Typing 113 lines in a block cost 28.2 min — slightly over the 80-line
  pace; the harness charged it, which feels steep for a clean first draft.
Feeling: satisfied 5/5, confidence 5/5.
Done: task complete.

BLOCK DONE
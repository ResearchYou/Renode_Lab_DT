# Journal of Sofia Martins

## Block 1, start (~min 0)
Doing: read problem.md carefully and `firmware/src/control.c`, `control.h`, `registers.h`, `test_control.c`.
Notes from reading:
- "One virtual second = one plant minute". All times in the task are virtual seconds; `now_us` is microseconds.
- Terms I had not met before and their definitions (source: problem.md Glossary): VFD, HMI, PLC, RS-485, coil, holding register, clearwell, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT, reading vs plant truth, `_x100`/`_x10`, hysteresis, latch, interlock, integrator/saturation/anti-windup, fail-safe, mirror, heartbeat, probe, retry chain, 8E1, p95. The glossary is clear, though very dense; I had to keep going back to it.
- Things not defined explicitly: the abbreviation "clt" and "ds" appear in the checks (I assume clt = true chlorine, ds = dose setpoint, from context). "F4/F16..." are fault ids from the table, defined there.

Equations (before coding):
Level hysteresis: `on` if `level_valid && level < 1200`; `off` if `level_valid && level > 1800`; else hold. Overtemp (`pump_valid && motor_fault == 3`) -> off. Output: `speed = 70` if on else 0.
Turbidity latch: `turb_valid && turb > 400` -> latch=1, valve closed. Release only if `turb_valid && turb < 200` continuously for `now - start >= 2,000,000 us`. Invalid or `turb >= 200` resets the timer. Valve open = !latch.
Chlorine PI: `error = (80 - cl_x100)/100`, `next = I + 12*error*dt`, anti-windup if output would exceed 400 with error>0 or go below 0 with error<0, `I = clamp(next,0,400)`, `out = round(clamp(I + 8*error,0,400))`. First valid call after invalid: `I = 190`, `dt = 0`. Invalid: 180.
Alarms: base from `sched_alarms() & ALARM_SCHED_MASK`; bits 1..5 from inputs as in the table; state 2 if latched, else 3 if !cl_valid, else 1.

Plan: write `control_level`, `interlock_turbidity`, `alarms_update` first (I will leave `control_chlorine` stub for the next block so I stay within the typing pace), run `check`, then `control_chlorine`.
Feeling: confidence 3/5, frustration 2/5. The maths is straightforward; the C bit masks and the many abbreviations take me time.

## Block 1, after coding and check (~min 33)
Doing: wrote `control_level`, `interlock_turbidity`, `alarms_update` and their static state in `control.c`; left `control_chlorine` as the stub for the next block.
Issue: first `check` refused to start because I had 71 typed lines (over the 60-line allowance); I compacted the alarm and interlock code to 50 lines.
Result: `check` -> `test_modbus: all pass`, PASS `control_level`, PASS `interlock_turbidity`, PASS `alarms_update`; `control_chlorine` still fails as expected (stub).
Feeling: confidence 4/5, frustration 2/5. Good that the three non-PI functions pass the sample tests; the compiler line counting was a small surprise.
Next: implement `control_chlorine` PI with anti-windup and fail-safe, then run `check` again and the twin.
BLOCK DONE

## Block 2, before run (~min 53)
Doing: wrote the chlorine PI as in problem.md "control_chlorine(out, in, now_us)": reset integrator to 190 and dt=0 on first valid call after an invalid period; error=(80-cl_x100)/100; next=I+12*error*dt; anti-windup holds I when the output would pass 400 with error>0 or go below 0 with error<0; clamp I to [0,400]; output=round(clamp(I+8*error,0,400)); fail-safe 180 when invalid. `check`: all host tests PASS (modbus, level, chlorine PI, chlorine failsafe, interlock, alarms).
Expect: twin run passes most checks; will see what the plant log says.
Feeling: confidence 4/5, frustration 1/5. The PI test matching the worked example exactly is reassuring.
Next: `run-twin`, then read the report.

## Block 2, after run (~min 88)
Result: `run-twin` exit 0, 47 of 47 points, all 12 control checks beyond the starter PASS: level-band (1033..1867 mm), chlorine-band (89% in band, settled 79..80 x100), dose-response (194->220), turbidity-interlock (close 32 ms, reopen 28.47 s), failsafe-dose (dose 192 at 12.76 s, 166 then 164 after second outage), anti-windup (36 mL/h at 6.60 s), alarms and pump/level checks all PASS. Bus "given" checks also all PASS.
Feeling: confidence 5/5, frustration 1/5. Very satisfying; my first twin run passed completely, and the anti-windup formula from the statement behaved as predicted.
Next: nothing left to change; session done.
BLOCK DONE
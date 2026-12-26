# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and control.c/control.h. The four functions are stubs; the bus/scheduler is already done.
Noted equations from problem.md:
- Level: hysteresis state starts off; valid <1200 -> on, valid >1800 -> off, else hold; pump_valid && motor_fault==3 -> off (overrides).
- Chlorine: error = (80 - cl_x100)/100 mg/L; dt from previous valid call; integral starts 190 on first valid; anti-windup hold when output would exceed 400 with error>0 or go below 0 with error<0; integral clamped 0..400; output = round(clamp(integral + 8*error,0,400)); invalid -> 180 and reset on next valid.
- Turbidity: >400 latches closed; valid <200 for 2 s continuous reopens; invalid or >=200 resets the 2 s timer; valve starts open.
- Alarms: start from sched_alarms() & ALARM_SCHED_MASK; add bit1 latched, bit2 level>2200 valid, bit3 level<800 valid, bit4 cl_valid && (cl<50||cl>100), bit5 pump_valid && motor_fault!=0; call sched_alarm_changed() on change; state 2 if latched else 3 if !cl_valid else 1.
Some abbreviations I had to look up: NTU, VFD, HMI, SCADA, RTU, PDU, FC, T3.5, T3.5? "F16", "_x100" (0.01 unit). The glossary defines them; "T3.5" says 2.0 ms at 19200 8E1. "pump-cycling ... motor never overheats" relates to >90% for 10s (we use 70%).
Doing: wrote all four functions in control.c. First rewrite was 108 typed lines, over the 90-line allowance, so I compacted it (removed blank lines / one-line ifs) to 72 lines.
Result: check passes: test_modbus all pass, and all 5 control sample tests PASS (test_control_level, chlorine PI, chlorine failsafe, interlock_turbidity, alarms_update).
Feeling: confidence 4/5, frustration 1/5. The equations were clear; the line budget caught me off guard.
Next: run the twin once to see all 30 checks.

## Block 1, run 1 (~min 48)
Doing: ran the twin on the first try with the compacted control.c.
Expect: all checks pass, since the host samples passed and the logic follows problem.md literally.
Result: ALL 47 of 47 points pass, task progress 12 of 12 checks beyond the starter. level-band 1017..1855 mm, chlorine 89% in band and settled at 0.79 mean, interlock closed in 32 ms and reopened at 28.38 s, failsafe and anti-windup pass, 4 pump starts, no overtemp.
Feeling: confidence 5/5, frustration 1/5 (only the typing allowance surprise). I am done; the task passed.
Next: write feedback.json when the harness asks.
BLOCK DONE


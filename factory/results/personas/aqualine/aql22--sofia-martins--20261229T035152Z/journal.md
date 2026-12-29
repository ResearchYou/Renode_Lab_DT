# Journal of Sofia Martins

## Block 1, sitting down (~min 0)
Read problem.md carefully. Glossary helped, but some abbreviations are only explained later or not at all: "F16" is used in R7 before the fault table defines it; the checks use "clt" and "ds" without defining them in the glossary ("true chlorine" and "dose" from context). "T3.5" is defined. I do not know Zephyr/Renode/CRC well but the starter handles the bus, so I only touch control.c.

Math I write down first (source: problem.md "control_chlorine"):
- error e = (80 - cl_x100)/100 mg/L
- output = clamp(round(I + 8.0*e), 0, 400) mL/h
- I starts at 190, I += 12.0*e*dt on each valid call (dt from now_us), anti-windup when saturated in direction of error
- if cl_valid false: 180 mL/h and restart I=190 on next valid call with dt=0.
Level: pump state off initially; <1200 on, >1800 off, else hold; overtemp fault forces off.
Turbidity: >400 latches closed; <200 continuously 2 s reopens; 200 resets timer; invalid resets timer.
Alarms: bits by exact table; call sched_alarm_changed only if word changed; state 2 storm, else 3 if cl invalid, else 1.

Feeling: confidence 3/5 on the maths, 2/5 on C details (signed/unsigned, float rounding, static state). Next: edit the four functions, run host tests.

## Block 1, after check (~min 28)
Doing: wrote control_init, control_level (hysteresis + overtemp latch via pump_on=false), interlock_turbidity (latch, 2 s timer reset on >=2.00 or invalid), interlock_storm. Left control_chlorine and alarms_update stubs for the next block.
Typing-left said 45/90 lines, block costs 30 min.
Ran `check`: test_modbus all pass; test_control_level PASS; test_interlock_turbidity PASS; control_chlorine and alarms_update still FAIL as expected (stubs). Full log logs/check-01.log.
Feeling: confidence 3/5, frustration 2/5. The timer logic for the 2 s reopen I wrote with a bool `below`; I think it is right but I am not sure about the exact instant the check considers the first valid below-2.00 reading.
Next: write alarms_update and control_chlorine (careful with anti-windup and rounding).

BLOCK DONE

## Block 2, before twin run (~min 42)
Doing: filled in control_chlorine (PI with base 190, dt from now_us, anti-windup by refusing to integrate when candidate dose passes 400 above target or 0 below target, manual +0.5 rounding) and alarms_update (bits from sched_alarms masked with ALARM_SCHED_MASK plus conditions, strict comparisons, sched_alarm_changed only on change, state 2>3>1).
Ran `check`: test_modbus all pass, all four test_control cases PASS (logs/check-02.log). Typing 40/90 this block.
Expect: twin run passes the functional checks; unsure about anti-windup timing in F7 and whether the first valid call after F10 resets dt properly.
Feeling: confidence 3/5, nervous about one-shot details but the smoke test matches the worked example.
Next: run-twin once.

## Block 2, after twin run (~min 46)
Result: run-twin PASSED 47 of 47 points, all 12 task checks beyond the starter green. Draw: seed 1113410274, level0 1540, storm 17.693 s.
Numbers that surprised me: failsafe-dose had 4/15 samples off at t=9.00 s (allowed by 1.0 s start allowance), dose at 9.00 was 53 mL/h; anti-windup dose after over-report was 36 mL/h; interlock reopened 28.26 s, 2.16 s after first answer at 26.11 (limit at least 2.0 s; detail says 0.1 s early at most).
Feeling: confidence 5/5, relief 5/5. The maths matched the plant behaviour first time, though I still find some fault-table abbreviations unclear (F16 appears before its definition; check details use `clt` and `ds` without glossary entries).
Next: done; write feedback when the harness asks.

BLOCK DONE


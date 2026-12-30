# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md and firmware/src/control.c, control.h, registers.h, tests/test_control.c.
Glossary helps with VFD/HMI/PLC/RTU/PDU/NTU/EMI/SCADA/FC/T3.5/SPLIT/hysteresis/latch/interlock/anti-windup. Some terms are still not spelled out (why two relays, what a "coil" physically is), but the register map is clear.
Equations I will use:
- level: state s initialized false; if valid and L<1200 -> s=true; else if valid and L>1800 -> s=false; then if pump_valid and fault==3 -> s=false. out.run=s, speed=70*s.
- turbidity: latched if valid and T>400; release only after 2 s of valid T<200 continuously; valve_open = !latched.
- alarms: start from sched_alarms() & ALARM_SCHED_MASK, OR bits 1..5 per rules; state 2 if latched, else 3 if !cl_valid, else 1. Call sched_alarm_changed() only if word changed.
- chlorine: error=(80-cl)/100; dt=time since previous valid call; first valid call after invalid sets integral=190, dt=0; anti-windup keeps next=integral if next+Kp*err would leave [0,400] in the same direction as err; integral=clamp(next,0,400); out=round(clamp(integral+8*err,0,400)).
Ambiguity noted: "above 4.00 NTU" and "below 2.00" — I take strict > and < (confirmed by test_control.c using 401/200/199).
Ambiguity noted: invalid level: problem says "0 or 4000 and above", actions.c passes level_valid = (level!=0 && level<4000) which matches.
I will follow the suggested order: level, interlock, alarms first, then chlorine; run firmware/tests/run.sh after.

## Block 1, check 01 (~min 36)
Doing: wrote control_init state, control_level (hysteresis + overtemp stop), interlock_turbidity (latch + 2 s calm timer), alarms_update (bits 1..5, state, sched_alarm_changed). Left control_chlorine stub.
Result: first check refused because I typed 67 lines (>60 allowance); I compacted the alarm ifs to single lines (54 typed lines now, block costs 36 min). test_modbus all pass; control_level PASS, interlock_turbidity PASS, alarms_update PASS; chlorine tests fail as expected (stub).
Feeling: confidence 4/5 on level/interlock/alarms, frustration 2/5 about the typing allowance — I lost time just formatting. I must write fewer lines per block.
Next: implement control_chlorine (PI with anti-windup and fail-safe) next block, then check, then a twin run.
BLOCK DONE

## Block 2, check 02 (~min 50)
Doing: implemented control_chlorine PI: fail-safe 180 when !cl_valid; on first valid call integral=190 and dt=0; then error=(80-cl)/100, dt in seconds, anti-windup holds integral when output would exceed 400 with error>0 or go below 0 with error<0; clamp integral and round output.
Result: check 02: all host sample tests pass (26 typed lines this block).
Feeling: confidence 4/5; the worked example matched exactly, but I am worried about real plant disturbances (F7, F16) and whether my reset of the integrator after outages matches what the checker expects.
Next: twin run 1 to see the real report.

## Block 2, run 1 (~min 52)
Doing: ran the twin after all host tests passed. Draw: seed 1108866731, phase 203 ms, level0 1539 mm, storm 17.544 s, back values 3.70 and 2.18 mg/L.
Result: ALL 47 checks PASS, 47 of 47 points, 12/12 checks beyond the starter. Highlights: chlorine 89% in band, settled at 0.80 mg/L; interlock closed 32 ms after first >4.00 NTU, reopened after 2 s below 2.00; dose anti-windup 36 mL/h; pump 4 starts no overtemp; F16 doses 167 and 172 mL/h matched expectations.
Feeling: confidence 5/5, very relieved — the equations worked first time. Frustration from block 1 typing allowance is gone. I still think the problem text was dense for a first-time reader (many abbreviations, long fault table), but the glossary was essential.
Note for feedback: strict inequalities (above 4.00, below 2.00, 0.50..1.00 inclusive) were only unambiguous after looking at test_control.c; the statement says "above 4.00" but the constant is named TURB_INTERLOCK_X100 = 400, which could confuse someone. Also the note that the first valid call after invalid resets the integrator mattered a lot for F16.
Next: task passed, session ends; ready for feedback.json.
BLOCK DONE


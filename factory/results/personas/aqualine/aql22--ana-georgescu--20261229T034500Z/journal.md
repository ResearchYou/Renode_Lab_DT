# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, registers.h, control.h, actions.c, sched.c, test_control.c.
Starter bus/scheduler looks complete; actions.c control_cycle feeds inputs and calls the four stubs. One thing I note: inputs.pump_valid only ever gets set true in action_poll_pump, so after the VFD has answered once it stays true even if offline — matches "has answered at least once" in control.h, fine.
Noticed an oddity: actions.c line 109/129 has blank lines where something may have been removed, and line 137 closes apply_control with an extra indent; harmless. Also F7 behaviour requires conditional integration based on the dose (not a post-clamp integrator), otherwise the integrator winds to 0 and recovery fails the 22 mL/h anti-windup check. I'll implement anti-windup as: skip integrator update when dose is already past 0/400 in the direction of the error.
Plan: implement all four functions at once (spec is crystal clear), run check, then twin.
Wrote control.c (all four + control_init) and ran `check`: test_modbus all pass, all four control smoke tests pass. Typing 135 lines, block costs 33.8 min already.
Next: run the twin once and read the report.
After run 1: 47/47 pass, all 12 control checks green on the first twin run (draw seed 337979651, level0 1465, storm 17.778 s).
- level: band 1052..1884, 4 starts, no overtemp/overflow; hysteresis judged 2 starts/1 stop.
- chlorine: 89% in band, settled 80.0 mean; dose-response 193->220; anti-windup recovery 33 mL/h at 6.40 s (limit >=22 by 6.5). My conditional-integration reading (skip integration when dose already past limit in error direction) was the right one: held integrator ~33 mL/h gives >=30 recovery.
- failsafe/F16: 192 at 12.76 s, 178 then 191 after second outage, all within tolerance.
- interlock: close 31 ms, reopen 28.44 s, 2.19 s after first answer at 26.25 s.

Realism / mentor notes:
1. Starter control_cycle sets inputs.pump_valid/motor_fault only inside action_poll_pump, and control_cycle called from other poll handlers reuses stale motor_fault. On real hardware a VFD going offline would need pump_valid to fall; here "has answered at least once" is documented but a student may be confused why offline VFD keeps last fault code in the alarm word.
2. Real overtemp on a VFD usually requires a reset/fault-reset coil; here it clears by itself and the pump restarts on the next level <1200 reading. Fine for a lab but should be explained to students.
3. Hysteresis with a 600 mm band plus 6 L/mm tank and outflow up to 550 L/min means pump swings are large; 4 starts in 30 s is plausible.
4. The anti-windup rule wording "a call whose dose would pass a limit in the direction of the error ... adds nothing" distinguishes a held integrator (~33 mL/h) from a clamped-at-zero one; students will very likely implement post-clamp and fail dose-antiwindup (recovery ~7 mL/h). This is the subtlest part of the task and mentors should explain it with the check detail, not just the glossary.
5. Typical student traps: strict >/< at 4.00/2.00 NTU and 2200/800/0.50/1.00; turb_valid must not depend on STATUS; resetting PI on any invalid call (including STATUS 0) not just offline; calling sched_alarm_changed only on change; F16 second reading needing the normal dt integration between the two.

Session solved in one block, one twin run, zero hints. Typing 135 lines (33.8 min cost). BLOCK DONE
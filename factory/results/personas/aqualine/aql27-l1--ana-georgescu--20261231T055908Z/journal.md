# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely once and the starter: control.c stubs, control.h, registers.h, actions.c, sched.h, test_control.c. Bus/scheduler/mirror code is done and looks sane; only the four control functions are stubs. Renode I only know by name, so the twin itself will be new to me.

Notes for the mentor debrief: the starter's `actions.c` calls control_cycle on every reply, 10-15 Hz variable dt; the PI as specified is textbook anti-windup. Fault table is dense but every rule is unambiguous. One thing to watch on real hardware: the HMI block write and control outputs share one bus with no priority scheme; the twin's 30 s run will tell whether the timing holds.

## Block 1, check 1 (~min 10)
Doing: wrote control_level (hysteresis + overtemp), control_chlorine (PI with base 190, anti-windup, failsafe 180), interlock_turbidity (latch >400, 2 s calm <200, invalid restarts timer), alarms_update (sched bits kept, compare last word, call sched_alarm_changed only on change, state 2/3/1).
Expect: all host sample tests pass.
Result: PASS for all five test_control cases, test_modbus all pass.
Feeling: confidence 4/5, frustration 1/5. Straightforward spec, code is 114 lines so the block costs ~28 min at my pace.
Next: twin run to see the real timing behaviour and the scripted faults.

## Block 2, run 1 (~min 28)
Doing: unchanged code from check 1, ran the twin for the first time (draw: level0 1472 mm, storm 17.086 s).
Expect: the sample tests passed, but I expect to find at least a timing or latch corner on the scripted faults.
Result: all 47/47 checks pass on the first twin run; 12/12 task checks beyond the starter. Notable numbers: level 1061..1850 mm, chlorine 89% in band and exactly 80x100 through 21.0..24.5 s, valve closes 31 ms after the first >4.00 NTU reading and reopens 2.0 s after turbidity falls below 2.00 NTU, anti-windup recovers to 35 mL/h at 6.40 s, F16 first new dose 195 mL/h (expected 193.7..195.7). Alarm word matched plant truth in all 46 HMI samples.
Feeling: confidence 5/5, frustration 1/5. First-try pass; the lab is well specified and the sample tests were representative of the grader.
Mentor notes: (1) on the subject matter, the starter is unusually complete — bus, scheduler, retries, mirror, offline tracking all given; the exercise really tests careful reading of a spec (thresholds strict/non-strict, latch vs timer restart, anti-windup condition, reset-of-integrator on invalid) rather than firmware or Zephyr skills. (2) The API surface is plain C structs, not Zephyr devicetree/Kconfig/work-queue; a Zephyr engineer will not use their usual idioms here. (3) The twin behaved like a sane Modbus plant; no unrealistic hardware behaviour I could flag from one run. Things students will struggle with: strict inequalities at 1200/1800/2200/800/400/200, F10 invalid restarting the 2 s timer, F16 integrator reset, and keeping sched bits while calling sched_alarm_changed only on change. (4) One oddity in the report: at t=9.00 s the first fail-safe sample read 55 mL/h, explained as the start allowance — acceptable, but worth a sentence for students.
Next: session goal met (solve and time it); stopping here.
BLOCK DONE


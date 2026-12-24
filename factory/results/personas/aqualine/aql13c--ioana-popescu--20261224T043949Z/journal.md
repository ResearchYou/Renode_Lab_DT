# Journal of Ioana Popescu

## Block 1 (~min 25)
Doing: read problem.md top to bottom, then sections on control.c. Implemented control_level (static pump_on, on below 1200, off above 1800, overtemp clears it) and interlock_turbidity (storm latched, 2 s calm timer, invalid restarts timer) in firmware/src/control.c. Left control_chlorine and alarms_update as stubs for now (source: problem.md "Your task").
Expect: test_control_level and test_interlock_turbidity pass, the other two still fail.
Result: check showed both my functions pass, chlorine and alarms still fail as expected. Felt good that the hysteresis matched the sample test first try.
Feeling: confidence 3/5, frustration 1/5.
Next: alarms_update (sched bits, alarm bits, state) then control_chlorine PI.
BLOCK DONE

## Block 2 (~min 75)
Doing: implemented alarms_update (kept sched bits 0/5/6, set bits 1-5 per problem.md, state 2/3/1, call sched_alarm_changed on change) and control_chlorine (180 fail-safe while invalid, 190 base reset on first valid, dt=0, PI with Kp/Ki, anti-windup and clamp 0..400).
Expect: all sample control tests green.
Result: check says test_control: all pass. Good feeling, first time all green.
Feeling: confidence 4/5, frustration 1/5.
Next: run the twin and read the report details.
BLOCK DONE

## Block 3 (~min 116)
Doing: all sample tests pass; no code changes, run the twin to see the full-level report.
Expect: maybe most checks pass, worth checking level-band, chlorine-band, turbidity-interlock, alarm-word.
Feeling: confidence 4/5, slightly nervous about the timing checks.
Result: twin passed all 33/33 checks: level 1152..1849 mm, chlorine 91% in band, settled 61.0, dose rise 23 mL/h, storm close 118 ms/reopen 26.02 s, alarm-word 34/34 samples. All green first try.
Feeling: confidence 5/5, relieved and happy; the PI and hysteresis worked exactly as described in problem.md.
BLOCK DONE


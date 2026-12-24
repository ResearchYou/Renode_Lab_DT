# Journal of Ioana Popescu

## Block 1 (~min 60)
Read the problem statement once and looked at control.c, control.h, registers.h and the sample tests. The four stubs are named clearly. I implemented control_level (hysteresis + overtemp stop) and interlock_turbidity (latch + 2 s calm timer, invalid restarts the timer). I tried to write all four at once but went over the typing allowance, so I reverted control_chlorine and alarms_update to stubs to keep the block.
Ran `check`: control_level PASS, interlock_turbidity PASS, chlorine and alarms still fail as expected.
Feeling: confidence 3/5, a bit stressed that I spent 60 minutes because I typed too much in one block. "Nu inteleg" why writing the whole file counts every line against the allowance.
Next: implement control_chlorine and alarms_update in block 2.
BLOCK DONE

## Block 2 (~min 106)
Implemented control_chlorine (PI with 190 base integrator, 180 fail-safe while cl_valid false, anti-windup and clamps) and alarms_update (sched bits kept, all alarm bits, plant state, sched_alarm_changed on change). Ran `check`: all sample tests pass (control_level, chlorine PI, chlorine fail-safe, turbidity interlock, alarms_update).
Then ran `run-twin`: 43 of 43 points, all checks PASS — including level-band, chlorine-band, dose-response, turbidity-interlock, failsafe-dose, alarm-word, dose-clamp, dose-antiwindup, pump-overtemp, level-invalid-hold and interlock-invalid.
Feeling: confidence 5/5, relieved and happy it passed on the first full run. The only annoying part was the typing budget — writing the whole file at once cost me 60 minutes in block 1.
Next: done, lab passed.
BLOCK DONE


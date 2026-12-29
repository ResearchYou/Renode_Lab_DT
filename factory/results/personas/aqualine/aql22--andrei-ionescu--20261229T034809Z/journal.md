# Journal of Andrei Ionescu

## Block 1 (~min 0-25)
Read the starter first (actions.c, sched.c, modbus.c) then skimmed problem.md. Zephyr is new to me but the control loop is plain C, the rest is already written. Implemented all four functions in control.c: level hysteresis with overtemp latch, PI with anti-windup and fail-safe 180, turbidity latch with 2 s reopen timer, alarm word + state. Feels like a standard STM32 state machine, just different toolchain.
Ran `check`: frame tests and all four control smoke tests PASS. 105 typed lines, block cost 30 min.
Expect twin: most functional checks pass, maybe timing edge cases on interlock/invalid. Going to run the twin now.
Result: 47/47 points, all 30 checks PASS on the first twin run. 12/12 task checks passed. No hints needed. First try, honestly expected some timing issue on the 2 s storm reopen but it landed at 28.34 s vs 2.05 s after recovery. Done.
Feeling: confidence 5/5, satisfaction 5/5. Zephyr was less scary than expected because the starter did the bus/scheduler work; the rest is plain C control logic like STM32.
BLOCK DONE


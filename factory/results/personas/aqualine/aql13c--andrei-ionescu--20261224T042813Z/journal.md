# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Sat down, opened firmware/src first: main.c, control.c stubs, actions.c, sched.c, modbus.c, transact.c. Bus master/scheduler look done. Then skimmed problem.md. Typical Zephyr setup with CMake/prj.conf/overlay, not CubeMX. Wrote all four control functions in one go: level hysteresis with overtemp latch, chlorine PI with 190 base integrator and 180 failsafe path + anti-windup, turbidity latch with 2 s calm timer, alarm word preserving sched bits 0/5/6 and calling sched_alarm_changed on change. Feels straightforward. Ran check: test_modbus all pass, all five test_control cases PASS. Good, no compile errors for once. Next: run the twin and see the plant checks.

## Block 1, run 1 (~min 5)
Doing: ran the twin with the full control.c implementation.
Expect: all four plant checks green; if anything is off it is probably the chlorine settling or a timing edge.
Result: 33 of 33 points, every check PASS on the first twin run (chlorine 91% in band, settled mean 61.0, dose rise 23 mL/h, interlock close 118 ms, reopen 26.02 s, alarm-word 34/34 samples match).
Feeling: confidence 5/5, satisfaction 4/5. Done in one shot, which is what I expected but the toolchain was Zephyr/devicetree instead of CubeMX; still, the starter did the dirty work on the bus. The problem statement was long and the `alarm-word` / state rules had a lot of edge cases to read carefully.
Next: nothing to fix; would show this to the team lead. Feedback: the starter is clean, but the Zephyr wiring (overlay/pinctrl, prj.conf tick comment) is unfamiliar if you come from STM32 HAL; the host `check` loop saved a twin run.
BLOCK DONE
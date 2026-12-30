# Journal — Andrei Ionescu

## Block 1 (min 0-20)
Read the starter `firmware/src/*.c` first. Zephyr stuff (devicetree, Kconfig, `DEVICE_DT_GET`) is new to me, but the Modbus master/scheduler looks like a normal state machine. `control.c` is just four empty stubs; `control.h` already has all thresholds. Read `problem.md` for the exact four function rules (source: problem.md "Your task").
Wrote all four functions plus `control_init` in one go: level hysteresis with overtemp, PI with anti-windup and 180 failsafe, turbidity latch with 2 s calm timer, alarm word ORing sched bits. Avoided `roundf` (no libm worry in the Zephyr build), just `+0.5f` cast since clamped >= 0.
Next: run `check` (host tests) before touching the twin.
Result: check passed — test_modbus all pass, all 5 control tests PASS (check-01.log). Over the 70-line pace (109 lines, block costs ~31 min) but under the 140 hard allowance.
Feeling: confidence 4/5, satisfaction 4/5. Straightforward once the rules are written down.
Next: run the twin and read the report.
BLOCK DONE

## Block 2 (min 31-51)
Ran the twin (`run-twin`), one shot, 0 code changes. Build + all 47 checks PASS on the first run: 47/47 points, task progress 12/12. Everything from the control functions to the given bus layer held (level band 1067..1878 mm, chlorine 79..79 settled, turbitity interlock closed 33 ms, failsafe/F16 recoveries within tolerance, alarm word 46/46).
Feeling: confidence 5/5, satisfaction 5/5. Done in 31 minutes of session time, no hints needed. Zephyr itself was hidden behind the given bus/sched code; nothing about it made me fight the toolchain today, though the devicetree/Kconfig layer was mostly opaque.
BLOCK DONE
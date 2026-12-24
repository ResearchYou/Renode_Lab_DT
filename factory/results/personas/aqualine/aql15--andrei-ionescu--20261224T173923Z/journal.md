# Journal — Andrei Ionescu

## Block 1, start (~min 0)
Sat down, looked through `firmware/src/` first. Typical Zephyr starter: bus, modbus, scheduler, actions all done, only `control.c` has four stubs. Skimmed `problem.md` and the sample tests in `firmware/tests/test_control.c`, then wrote all four functions in one shot:
- `control_level`: static pump state, 1200/1800 mm hysteresis, overtemp clears it, invalid level holds state.
- `control_chlorine`: PI with 190 base on first valid call / after invalid, 180 fail-safe while invalid, anti-windup per the pseudocode, clamp 0..400 and lroundf.
- `interlock_turbidity`: latched above 400 (4.00 NTU), 2 s calm timer below 200, invalid restarts timer and holds latch.
- `alarms_update`: sched bits kept, bits 1..5 as specified, state 2/3/1, `sched_alarm_changed()` only on word change.
No STM32 HAL here so nothing to assume; C99 clean. I did not bother running `check` first, went straight to the twin.

## Block 1, run 1 (~min 3, twin waited 3 min)
Doing: wrote all of `control.c` (173 changed lines — apparently that bills as 49.4 min, the line-count accounting is a bit annoying, I just wrote the four functions).
Expect: all control checks green, maybe a subtle PI/anti-windup issue.
Result: 43/43 points, all 27 twin checks PASS on the first try. chlorine-band 89%, settled mean 78.5 vs target 80 (+/-4 allowed), dose rise 22 mL/h (need 20), close valve 75 ms, failsafe 180 correct, pump 3 starts, 0 overtemp.
Feeling: confidence 5/5, satisfaction high, slight annoyance at the virtual "typing time" costing 49 min for a 10-minute job. Tooling works, report is readable but the Renode run is slow compared to Keil/STM32CubeIDE flashing a board.
Next: nothing to fix; done.

BLOCK DONE
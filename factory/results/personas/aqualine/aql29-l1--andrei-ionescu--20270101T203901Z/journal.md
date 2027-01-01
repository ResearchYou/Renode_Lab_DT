# Journal

## Block 1, start (~min 0)
Read the starter first: actions.c, main.c, control.h, registers.h, then problem.md.
Classic embedded task: four functions in control.c, Modbus master and scheduler are already done.
Annoying that it's Zephyr, I don't know the devicetree/Kconfig stuff, but I don't need to touch it.
Wrote all four functions in one go: level hysteresis with overtemp stop, PI with anti-windup from
the formula in problem.md, latched turbidity interlock with 2 s calm timer, alarm word ORing the
scheduler bits and calling sched_alarm_changed on change. Used manual rounding instead of math.h.
Next: run the host tests (`check`).
Result: check passed all tests first try. Typed 115 lines, block already costs 32.9 min — I wrote
everything at once, as usual. Fine, host tests are green.
Next: run-twin to see the real plant checks.
Result: 47/47, everything green on the first twin run. Level, chlorine PI, storm latch, alarms all pass.
The Zephyr side was already done so I never had to touch devicetree/Kconfig. Toolchain took 200 s
wall for 30 virtual seconds — slow compared to a real debugger, but it worked.
Feeling: confidence 5/5, satisfaction 5/5. Quick win before lunch.
Next: done, write feedback if asked.
BLOCK DONE
# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the problem and starter. Level 1 app is clean: one thread, k_poll on grid timer + msgq, ISR pulses atomic add.
Plan for level 2:
- app.conf: CONFIG_TICKLESS_KERNEL=y (only allowed option).
- meter_pure.c: accept cmd 3 in parse, implement grid_change (origin = next old grid, period = new), sorted stable defer insert/take.
- app.c: carry arrival tick with each received frame (needed for tr+t), defer queue + timer. Due tick = arrival_tick + 2*t + 1 so send is never before tr+t (last byte can land up to 500 us into the tick) and within 1600 us.
- Period cmd: change grid at arrival tick, reschedule grid timer from current tick after processing any grid expiry first.
- Temp: read only at grid instants, reuse last value in answers (deferred says "last temperature read at the answer time").
Realism notes so far: pulse ISR re-enables the level IRQ inside meter_pulses_take; fine. UART byte callback in IRQ pushing to msgq is ok in Zephyr but real ISR should not do much; here only 7 bytes.

## Block 1, before run 1 (~min 20)
Did: implemented meter_grid_change, defer queue, cmd 3 parse, tickless app.conf, and rewrote app.c with arrival-tick-stamped frames, deferred timer (due = arrival_tick + 2*t + 1 to stay after tr+t and within 1600 us), grid-first ordering and reschedule on period change. Native check: 38/38 pass.
Expect: build ok, host tests, trusted-inputs, run-completes, idle-cost, period-change, pulse-cost, answer-deadline, deferred-deadline, temp-grid all green or clear failure to learn from.
Feeling: confidence 4/5, curiosity 2/5 about exact deferred timing and idle count in the twin.
Next: run-twin.

## Block 1, after run 1 (~min 24)
Result: all 13 checks and 29/29 points passed on the first run (random seed 1361215002). Deferred window, period change, idle, burst and temp-grid all green.
Feeling: confidence 5/5, satisfaction 4/5. The timing model was the main trap: the last request byte can land anywhere in a 500 us tick, so scheduling directly at floor(tr)+t would have sent up to 500 us early; adding one tick fixed it.
Mentor notes (realism / teaching):
- The "last byte falls anywhere inside a tick" fact is the key insight; students who schedule at the arrival tick will be early by up to 500 us and may blame the grader. A hint about ticks vs. microseconds would help.
- `CONFIG_TICKLESS_KERNEL=y` alone drops idle from ~306k/s to ~2.3k/s; the starter's k_poll loop is otherwise already sleep-friendly. Realistic enough for Zephyr.
- Initialising the deferred due tick as arrival + ticks(t) + 1 gives at most one tick (500 us) of lateness plus wake latency, comfortably inside 1600 us.
- Ordering matters: process a due grid read before a period command in the same tick, and reschedule the grid timer from the current tick using the new grid.
- The twin does not show real Sleep/Stop current, only instruction count; said so in the statement. In real hardware, UART byte ISR doing k_msgq_put and the pulse ISR calling sys_read32 would be fine, but the 1600 us deferred window on a 500 us tick is tight if logging/printf is left on.
- Starting app.conf contains only a comment; students may forget that the file must literally contain the single option or the build check complains.
Time used: about 24 minutes of 120, 1 twin run, 0 hints, 1 check.
BLOCK DONE


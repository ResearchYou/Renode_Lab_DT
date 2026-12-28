# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom and looked at meter.h and the starter app.c. I understood the request/answer frame layout, CRC-8, and the temperature grid. The pure functions are first on the "where to start" list, so I'll do those before touching interrupts/sleeping. I do not know much about Zephyr sleeps or ISRs yet; I'll get there section by section.

## Block 1, after check (~min 25)
Doing: wrote the five pure functions in meter_pure.c (CRC-8 via the 0x07 polynomial, parse, answer build, grid_next, grid_change).
Expect: all host tests pass.
Result: 20 of 20 cases right on the first try. Good.
Feeling: confidence 4/5, frustration 1/5. The pure part was straightforward from the examples; the interrupt/sleep part is what worries me.
Next: read the "what wakes the firmware" part and plan app.c. I don't know Zephyr interrupts/timers or how to sleep until the next grid tick; I may need a hint for the timer/sleep API.

BLOCK DONE

## Block 2, before first run (~min 64)
Doing: wrote app.c. Pulse callback reads meter_pulses_take() under irq_lock and adds to a counter. Byte callback assembles the 7-byte request, parses it, snapshots pulses and last temperature, builds the answer into a pending buffer and gives a semaphore. Main thread sleeps with k_sem_take timeout until the next grid instant (meter_grid_next), reads temperature on the tick, otherwise sends the pending answer. I used k_sem_take, irq_lock and K_TICKS from Zephyr kernel; not sure the sleep timeout wakes exactly on the tick.
Expect: build ok, answers maybe timing/pulse issues.
Feeling: confidence 3/5, frustration 2/5. Worried about the wake timing and the sleeping cost.
Next: run-twin and read the report.

## Block 2, after run 1 (~min 66)
Doing: ran the twin with the new app.c.
Expect: build ok, maybe timing errors.
Result: all 10 checks passed, 21 of 21 points on the first run! Answers, deadline, pulses, temp value, grid, idle cost all green.
Feeling: confidence 5/5, frustration 1/5. I was honestly surprised the sleep timeout lined up with the grid ticks so cleanly.
Next: lab is finished at level 1. I'd like to understand k_sem_take timeouts and irq_lock better for the exam.

BLOCK DONE
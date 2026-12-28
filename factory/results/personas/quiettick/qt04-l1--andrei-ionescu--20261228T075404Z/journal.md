# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 12)
Read the starter code first: meter_io.c is clear enough, meter.h spells out
the pure functions. Skimmed problem.md after. Implemented CRC-8 (poly 0x07),
parser, answer builder and grid_next/grid_change in meter_pure.c; host check
20/20 green. Wrote app.c in one go: byte ISR assembles 7-byte frames and
queues them on a counting semaphore, a thread builds and sends the answer;
pulse ISR immediately does meter_pulses_take() and accumulates; one Zephyr
k_timer fires at t0 and then every period, its expiry callback reads the
temperature. Thread blocks on the semaphore otherwise. No FreeRTOS names:
k_timer_init/k_timer_start, k_sem_take/give, irq_lock. Expected: build and
host tests green, maybe some timing subtlety on the grid or pulses.
Feeling: confidence 4/5, annoyance 2/5 (why does every RTOS need its own
timer init ceremony; CubeMX HAL at least had one naming convention).

## Block 1, after run 1 (~min 15)
Result: 21/21, all 10 checks green on the first run. Seed 1918119622,
30.01 s simulated. Build clean, 44/44 pure cases. Timings passed: 2000 us
deadline, grid window, pulse count, idle instruction budget.
Feeling: confidence 5/5, satisfaction high. The Zephyr side was less alien
than expected: k_timer and k_sem behave like FreeRTOS timers/semaphores
with different init calls. meter_io.c doing the IRQ plumbing helped a lot.
Next: nothing to fix at level 1; done.
BLOCK DONE


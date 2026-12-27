# tc11: prediction, written before any other change (27 Dec, about 21:20)

Host model run at seeds 1 and 2 (`cage.simulate`), no image built yet. The assertion the trap stands in for is in the
base image's Zephyr 4.4.1: `kernel/thread.c:791`, `__ASSERT(!arch_is_in_isr(), "Threads may not be created in ISRs");`
(run `tc11-zsrc`).

1. **`created_in_the_interrupt_handler` with the trap**: the firmware stops at its first stuck-release cut with the
   console line `TIMECAGE: thread created in an interrupt handler, ...`. At both seeds these fail: `release-once`,
   `release-latency`, `deadline`, `priority`, `critical-deadline`, `budget-cut`, `mode-change`, `mode-return`,
   `miss-report`, `stuck-cut`; `run-completes` passes. The model also fails `overrun-report`; the twin, I expect, does
   not, because the mutant reports the one cut before the timer handler runs.
2. **Reference logs byte-equal to tc10c's**: about 48 of 60 (L1 and L2 20 of 20 each, threads are created before the
   grid starts; L3 about 8 of 20, each re-creation costs a few more instructions and can move a time by 1 us).
3. **`__arm__` mutants** (the host suite passes both): `rta_floor_on_target` (L1) fails `analysis` at both seeds;
   `window_trips_one_early_on_target` (L2) fails `mode-change` at both seeds.
4. **Smallest margin per level** (completion over deadline): as tc10c, 32.5 / 33.5 / 38.9 %, each within 0.5 points.

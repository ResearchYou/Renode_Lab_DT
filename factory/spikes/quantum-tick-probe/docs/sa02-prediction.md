# sa02 prediction: the tick equal to the quantum

Written before the first run and before the per-node tables, from the code (`gs_plan.py`,
`gen_resc.py`, `GridClock.cs`, the probe) and sa01's rule. Q = 500 us, tick 500 us, four machines.

- **3a nominal.** All four keep true time. Non-last edges are late by a constant 0 to Q.
- **3b fast (+10, +100 ppm), non-last.** Period just below Q: two expiries fall inside one quantum
  once per wrap and one is lost. Measured rate 0 ppm (exactly the true rate), edge lateness
  constant. The uptime and `k_cycle_get_32` are then true time.
- **3b slow (-10, -100 ppm), non-last.** Drawn rate kept (nothing to lose); lateness a sawtooth
  between 0 and Q with period Q / (ppm x Q): 5 s at 100 ppm, 50 s at 10 ppm.
- **3b last machine.** Drawn rate kept both ways, edges drift smoothly (-12 ms after 120 s at
  +100 ppm), no step.
- **3c Q = 100 and 250 us.** Drawn rate kept on every machine; non-last late by 0 to Q.
- **3d tickless, Q = 500 us.** Drawn rate kept on every machine, fast ones too: the SysTick is not
  reloaded every 500 us, so there is nothing to merge. Late by at most Q.
- Risk to all of these: if Renode rounds the SysTick period to whole microseconds, +-10 ppm
  would not show at all.

## Scenarios

- **GridSync:** pmu3 differs in no judged number beyond what its own draws explain. GridClock's
  1 ms tick lies on the 500 us grid and the model stamps frames and reads in its own ticks, so an
  interrupt up to 500 us late on pmu1/pmu2 reads the same tick. The one possible trace: the time
  of a firmware action (first LOCKED, HOLDOVER) later by about one model tick, below 0.1 % of the
  limit. The kernel's uptime is a true-time reference on pmu1/pmu2 when their draw is positive.
- **SkyPatch:** n2 differs in no judged number; a timer equal to Q on the grid keeps time, n0 and
  n1 are at most 500 us late, against limits in seconds and in bytes.

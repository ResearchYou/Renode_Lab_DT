# UndaVerde uv04 prediction: what makes the run expensive

Committed alone before the first uv04 run.  All runs are 60 virtual s of the uv03
fallback topology (four Zephyr controllers SMOKE_MODE=2, C# centre, same seed, four
controllers' clock errors +180/-220/+270/-300 ppm), unless the row says otherwise.
Baseline B0 = quantum 100 us, tick 2000 Hz, tickless off, control loop 1 ms
(= uv03 `fallback60a/b`: 179.65 / 160.79 s wall, 2 719 552 / 2 593 676 KiB).

## Wall seconds expected (and why)

| Config | Change from B0 | Wall s expected | Why |
|---|---|---:|---|
| B0 | none | 150-180 (point 170) | uv03 fallback60a/b 160-180 s |
| Q1 | quantum 1 ms | 95-130 (point 110) | 10x fewer global meetings (10 000/s -> 1 000/s); meetings are not the whole cost (Zephyr tick and loop remain) |
| Q5 | quantum 5 ms | 60-95 (point 75) | 200 meetings/s; most quantum-synchronisation work gone |
| T1 | `CONFIG_SYS_CLOCK_TICKS_PER_SEC=1000` | 115-145 (point 130) | half the SysTick interrupts on four CPUs (8 000/s -> 4 000/s); 1 ms loop still wakes 4 000/s |
| TL | `CONFIG_TICKLESS_KERNEL=y` | 100-140 (point 120) | periodic 8 000 tick/s replaced by timer re-arms; the 1 ms loop still sleeps 4 000/s on four CPUs |
| L10 | control loop every 10 ms | 110-145 (point 125) | control-loop wakeups 4 000/s -> 400/s; heartbeat/PED_R times kept on 100 ms / 1 s schedule; tick and meetings remain |
| ALL | Q5 + T1 + TL + L10 | 35-70 (point 50) | cheapest of each together; remaining cost is machine stepping and UART/hub, not timers |

Peak RSS expected to stay near the uv03 fallback60 level (2.5-2.7 GiB) for every
configuration: it is dominated by the four machines and their Renode memory, not by the
number of timer events; a cheaper configuration may be 0.1-0.2 GiB lower.  If any
configuration does not build or fails to run, its error is reported, not hidden.

## Logged times expected to move

- B0: unchanged from uv03 fallback60 (`lamps0.log` `2000000 PED_G 1`, edges 2000000 /
  2000000 / 2000000 / 2000001 us; measured ppm +191/-209/+281/-290).
- Q1: lamp edges produced by sleeps (MAIN_R 100 ms heartbeat, PED_R 1 s drift edge) move
  onto the 1 ms quantum grid, by up to 1 ms; the broadcast reaction (ISR) is expected to
  stay 0-1 us or grow by at most one quantum; measured ppm over 60 s gets a grid error
  of about +-16 ppm.
- Q5: same, grid 5 ms: sleep-driven edges move by up to 5 ms; broadcast reaction at most
  one quantum (expect 0-1 us if the timer splits the quantum); ppm grid error about
  +-83 ppm.
- T1: 1 ms tick instead of 500 us: sleep-driven edges may shift by up to 1 ms (phase
  relative to the 1 ms loop is unchanged); broadcast reaction unchanged (0/0/0/1 us);
  ppm within +-16 ppm.
- TL: tickless sleep wakes on the exact requested time: sleep-driven edges may shift by
  up to 0.5 ms from the tick-aligned baseline; broadcast reaction unchanged; ppm closer
  to the configured +180/-220/+270/-300.
- L10: heartbeat (100 ms) and PED_R (1 s) are kept on the loop-count schedule 10/100 and
  100/1000, so their logged times should stay within 1-2 us of B0; broadcast reaction
  unchanged.
- ALL: 5 ms grid as Q5 for sleep-driven edges (up to 5 ms shift, ppm grid error about
  +-83 ppm); broadcast reaction expected 0-1 us, worst case one quantum.

## Pod 2 predictions

- ALL at 90 virtual s twice: wall ~60-110 s each (linear in virtual time), peak RSS
  2.7-3.1 GiB (90 s is larger than 60 s as in uv03), the five logs `cmp`-identical
  between the two runs (repeatability holds for every setting tried so far).
- One-machine calibration, fixed loop of CAL_ITERS = 0 / 1000 / 10 000 iterations in
  the button interrupt handler before the PED_R lamp write: each iteration is about
  60 ns (sk03: 60/601/6013 us for 1000 / 10 000 / 100 000 iterations), so button edge to
  lamp edge min/median/max should be about 0 / 0..1 / 1 us at 0 iters, about 60 us at
  1000 (grows by ~60 us) and about 600 us at 10 000 (grows by ~600 us).  If it stays 0
  at both, then either `SignalHead.OnGPIO` or the `io0.log` BTN line is written with a
  stale time (the candidate is `LogIo`/`OnGPIO` without `SyncTime` or the interval timer
  firing between quanta); the calibration is designed to expose which line is stale.
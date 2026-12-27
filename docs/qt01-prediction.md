# qt01 prediction (written before any pod)

Instructions and microseconds are virtual. 100 instructions are 1 us.

## Q1 rates, tickless, over the quiet window (instructions a second)
| timer | none | 1000 ms | 100 ms | 50 ms | 20 ms | 10 ms |
|---|---:|---:|---:|---:|---:|---:|
| predicted | 2 000 | 2 500 | 6 500 | 11 000 | 24 000 | 47 000 |

About 450 instructions an expiry (R8 assumes 300). 11 000 lies 54 % below the 20 ms figure and
69 % above the 100 ms figure; 50 ms is on the line.

## Q2
`IsHalted` from the peer's timer handler works: `CUT` at the first sample (0.1 s), `SAMPLE` lines go
on to 30 s, `END` written, Renode exit 0. Wall: `k_yield` spinner about 20 s, `for(;;)` about 8 s.
Peak memory about 850 MiB.

## Q3
Count over 10 s of a sleeping firmware: ticking about 3 070 000, tickless about 20 000 (the spike's
44 116 includes boot). A halted CPU's count does not move at all.

## Q4
- Absolute-timeout `k_timer`: the grid is kept, the error does not add up with the periods; ticking
  the reads drift early by about 300 us in 30 s, tickless late by under 200 us.
- Pulse read in the handler: one `PRD` an edge, no empty read. Deferred to a work item: an empty
  `PRD n=0` after every edge.
- `irq_lock` then `k_sleep`: not masked; `PRD` and `ANS` at once. `irq_lock` then `k_busy_wait`:
  `PRD` and `ANS` only after unlock, two edges give one `PRD n=2`, all 7 bytes kept.
- `uart_poll_in` with `k_msleep(1)`: 7 of 7 bytes, about 1.5 ms apart, no overrun.
- `printk` of 20 / 40 / 60 bytes: about 2 200 / 4 200 / 6 200 instructions; virtual time is
  instructions / 100 and nothing more.

## Q5 (predicted median, bound)
| cost | assumed | predicted | bound |
|---|---:|---:|---|
| boot to `START`, instructions | 15 000 | 20 000 | under 60 000 |
| boot to `START`, us | 500 | 250 | under 1 000 |
| timer expiry + thread wake + temperature read | 1 610 | 1 800 | 1 000 to 3 000 |
| received byte in the interrupt | 250 | 500 | 250 to 900 |
| answer (parse, build, send; bytes apart) | 3 000 | 3 000 | 1 500 to 5 000 |
| pulse interrupt | 600 | 500 | 300 to 900 |
| deferred pulse, whole (interrupts and work items) | 2 000 | 2 500 | 1 500 to 4 000 |

## Q6
30 s with the level 1 draw: ticking 24 s wall, tickless 18 s; peak RSS about 800 MiB; log about
1 000 lines and 30 000 bytes. Section 8's 18 to 25 s holds.

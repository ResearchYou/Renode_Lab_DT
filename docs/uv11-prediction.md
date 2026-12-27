# uv11 prediction: the level 2 reference on the twin

Written and committed before any pod of uv11. Design: level 1's 1 ms loop run on a disciplined
clock (first SYNC sets it, then only a bounded rate: proportional `slew_ppm` plus a slow integral),
MAIN green starting on the corridor grid, CROSS green ending 400 ms before the next grid point;
plan change and release leave the green after 1300 ms and wait all red for the grid.

## Typed lines added over level 1 (non-blank, non-comment)

| file | bus (R8) | clock, wave, silence, flash, reset (R9, R10, R13, R14) | plan change, preemption (R11, R12) | total |
|---|---:|---:|---:|---:|
| `src/frame.c` | 44 | 0 | 0 | 44 |
| `src/control.c` | 30 | 55 | 30 | 115 |
| `src/seq.c`, `src/plan.c` | 0 | 0 | 0 | 0 |
| total | 74 | 55 | 30 | 159 |

## Cost of one 90 s run on the base image

Renode 140 s wall (125..160), 160 CPU s, peak RSS 2.5 GiB; build 16 s; host suite under 5 s;
validator under 2 s. Two seeds do not fit 300 s with margin (about 310 s); one seed about 165 s.

## Worst of 20 seeds (1..10, 50001..50010), twin against host model

| quantity | limit | host model | twin expected |
|---|---|---:|---:|
| R9 offset ms | 5 | 0.114 | 2.5 (ms-quantised clock and stamps) |
| R9 cycle change ms | 6 | 0.007 | 2 |
| R10 band / plan MAIN | >= 0.75 | 0.9996 | 0.998 |
| R11 plan change, of 2 cycles | 1.0 | 0.574 | 0.75 (green cut at 1300 ms, then the grid) |
| R12 commanded green ms | 2500 | 1634 | 1800 |
| R12 recovery, of 2 cycles | 1.0 | 0.524 | 0.60 |
| R13 offset in silence ms | 5 | 0.112 | 3 |
| R14 fail-safe flash ms | 200 | 0.003 | 1.5 |
| R4 shortest green ms | >= 1000 | 1300 | 1299 |
| R6 clearance dev under preemption ms | 10 | 0.001 | 1 |

## Host constants expected wrong on the twin

- `FAULT_REACTION_US` 0: the line reaches the loop up to 1.4 ms later (quantum on c0..c2, 1 ms loop).
- `FRAME_REACTION_US` 103: a byte reaches the loop 0..1.4 ms later.
- `BOOT_ALIVE_US` 500 ms: right to the microsecond (the C# centre plays the host's plan).

## The three faulted references (seeds 1 and 2)

| patch | checks expected to fail |
|---|---|
| `drift_not_corrected` | corridor-offset, plan-change, preemption, holdover-silence |
| `bad_crc_accepted` | bus-filter, cycle-split, green-wave |
| `preempt_cuts_ped` | pedestrian, min-green |

SPEC section 6 names one check for each; the extra ones follow from the same fault.

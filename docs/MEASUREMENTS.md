# QuietTick: reference proof and costs (build steps 2 and 3, runs `qt02-*`)

Zephyr 4.4.1, Renode 1.16.1, image `renode-lab/base:zephyr4.4.1-renode1.16.1`. 100 instructions are
1 us. Seeds 1..20 and 50001..50020, 30 virtual s a run.

## Reference proof: 40 of 40 runs pass every check at each level (`qt02-d5-l1`, `qt02-d5-l2`)

| Quantity | L | Limit | Twin worst (seed) | Model worst, same seeds | Twin - model | Margin |
|---|---|---:|---:|---:|---:|---:|
| answer latency, us | 1 | 2000 | 24 (15) | 21 | +3 | 98.8 % |
| | 2 | 2000 | 26 (1) | 21 | +5 | 98.7 % |
| read after its grid instant, us | 1 | 2000 | 2 (1) | 11 | -9 | 99.9 % |
| | 2 | 2000 | 550 (8) | 83 | +467 | 72.5 % |
| read before its grid instant, us | 1 | 600 | 297 (3) | 294 | +3 | 50.5 % |
| | 2 | 600 | 0 | 0 | 0 | 100 % |
| quiet windows, instr/s | 1 | 600 000 | 308 113 (4) | 307 682 | +431 | 48.6 % |
| | 2 | 18 000 | 4601 (6) | 4095 | +506 | 74.4 % |
| busiest 100 ms, instr | 1 | 2 000 000 | 47 615 (50006) | 46 406 | +1209 | 97.6 % |
| | 2 | 2 000 000 | 18 498 (1) | 17 417 | +1081 | 99.1 % |
| instructions a pulse in a burst | 2 | 5000 | 259 (9) | 237 | +22 | 94.8 % |

The 550 us is one read of 943 (seed 8, the 13th): one tick late in the tickless kernel, with no
event near it. The other 942 are at most 85 us late.

Two runs of seed 1 in one pod wrote identical `peer.log` at each level.

## Costs beside the assumed (the cost plan with each reference, n=58; `qt02-d5-l*`, row `cost`)

| Quantity, instructions | Model | L1 (ticking) | L2 (tickless) |
|---|---:|---:|---:|
| real answer, less 7 bytes of 135 | 2666 / 2915 (smoke, fixed bytes) | 2881 (2867..3034) | 3133 (3133..3135) |
| grid instant: expiry, thread, read | 1283 / 1665 | 1611 (to 1764) | 2101 |
| pulse interrupt | 79 | 83 | 83 |
| last request byte to first answer byte, us | 21 | 22 | 23 |

The second, empty pulse read of a deferred design comes 4 us after the first (model 3; `qt01-cost2`
and `qt01-fix1`, rows `cost_defer`, n=58, all equal).

## Q1: can the CPU's waiting state show a firmware that never waits? No

The peer hooked `TranslationCPU.AddHookAtWfiStateChange` and wrote the state on each `SAMPLE`
(`qt02-q1`, `qt02-parked1`; the change is not kept).

| Firmware | samples that read "waiting" |
|---|---|
| smoke firmware asleep, ticking / tickless | 199 of 300 / 300 of 300 |
| `k_yield` spinner, halt off, 3 virtual s | 0 of 30 |
| `main` in `for(;;);`, work from interrupts and the work queue (ticking) | 199 of 300 |

Renode reports a branch to itself as waiting, so the parked `main` reads as the sleeper does. A
ticking sleeper reads "not waiting" on the first 101 samples because samples fall on tick instants,
until the kernel clock's drift moves the tick away.

## Wrong firmwares, seeds 1 and 2

| Firmware | Failed checks | Runs |
|---|---|---|
| starter (stubs), L1 | `answers`, `answer-deadline`, `pulse-count`, `temp-value`, `temp-grid`, `idle-cost` | `qt02-d6-starter`, `qt02-d6-rest` |
| starter (stubs), L2 | the same and `pulse-cost`, `period-change` | `qt02-d6-rest` |
| `relative_sleep`, L1 | `temp-grid` | `qt02-d6-rel2`, `qt02-d6-rel2b` |
| `tickless_not_enabled`, L2 | `idle-cost` (307 067 and 307 120 instr/s) | `qt02-d6-tne`, `qt02-d6-rest` |

`run-completes` passes in all. The L1 reference with `main` parked passes every L1 check at seed 1.
A `relative_sleep` written as a `k_timer` restarted with a relative period passes every check
(`qt02-d6-rel`, `qt02-d6-rest` row `rel_s2`).

## Typed lines (`pace.py`)

| Level | `app.c` | `meter_pure.c` | `app.conf` | Total | Limit |
|---|---:|---:|---:|---:|---:|
| 1, from the stubs | 61 | 31 | 0 | 92 | 250 |
| 2, from the L1 reference | 6 | 2 | 1 | 9 | 250 |

## Wall time and memory
A run takes 9.5 s ticking and 7.1 s tickless, about 760 MiB; a pod of 43 runs peaks under 1 GiB.

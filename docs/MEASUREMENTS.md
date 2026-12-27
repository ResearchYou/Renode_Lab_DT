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
| 2, from the L2 starter | 7 | 2 | 1 | 10 | 250 |

## Wall time and memory
A run takes 9.5 s ticking and 7.1 s tickless, about 760 MiB; a pod of 43 runs peaks under 1 GiB.

## The images (build step 4, runs `qt03-*`)

Built from commit `058feb22`, clean tree, `lab build . --image renode-lab/quiettick:qt03-lN --build-arg LAB_LEVEL=N`.

| Tag | Digest | `du -sxm /` in a pod | Build, s |
|---|---|---:|---:|
| `qt03-l1` | `sha256:2d67246760bc6ea019717df4fb757c8db09fb64b54641f7ce4edb40e0202e1cc` | 9269 | 37 |
| `qt03-l2` | `sha256:a179d1031e69e97fc4834445f96dba11b2e1a35213d6873a2eff8ce1a76ddd68` | 9060 | 198 |

The base image (`kit1.6.1`) reads 9269 MB the same way, so the level 1 image adds under 1 MB. The level 2
figure, read on the other worker node, is lower than the base's and is not explained.

### Reference on the image, 2 CPU (`qt03-ref-lN`, `qt03-rows-lN`: 23 runs a level, 20 of them seeds 1..20)

| Quantity | L1 least / median / most | L2 least / median / most |
|---|---|---|
| Renode processor seconds | 10.1 / 10.2 / 11.1 | 7.7 / 7.8 / 8.0 |
| wall of a graded evaluation, s | 26.5 / 26.7 / 27.8 | 23.8 / 24.0 / 24.3 |
| peak memory of a row, MiB | 760 to 830 | 763 to 830 |

Of an evaluation's wall seconds the build takes 16, Renode 9 (L1) or 7 (L2). A pod of 41 rows peaks under 1 GB.

**Processor budget** (`grade.CPU_BUDGET_S`): three times the most, rounded up to 10 s. L1: 3 x 11.15 = 33.4,
so 40 s (3.6 times the most). L2: 3 x 8.00 = 24.0, so 30 s (3.75 times). Two other seeds in each level's mutant
rows used up to 10.6 s with the tick left on at level 2.

**Repeatability:** `peer.log` of the reference at seed 1 is byte-equal in two pods (`qt03-ref-lN`, `qt03-pair-lN`),
and at seeds 1 and 2 equal to qt02's runs of the same seeds outside any image.

**Never sleeping** (`yield_poller`): cut at 0.1 s, the evaluation takes 26 s (L1) and 25 s (L2) of wall time.
With the cap raised and the halt off (`qt03-q1`, rows `free_l1`, `free_l2`, stopped after as many wall
seconds as the level's budget has processor seconds): 1.1 virtual s of 30 at level 1 in 40 s, 0.8 s at level 2 in
30 s. Renode used about two cores, so the processor budget is spent earlier still: a spinner is far under
half of the plan.

### Inherited-firmware traits (variants of the level 1 reference, `qt03-q1`, `qt03-q1b`; seeds 1 and 2)

| Trait | Level 1 plan, ticking | Level 2 plan, tickless | idle instr/s L1 / L2 (limits 600 000 / 18 000) | instr a pulse L1 / L2 (limit 5000) | answer latency us (limit 2000) |
|---|---|---|---|---|---|
| thread waking every 5 ms | all pass | `idle-cost`, `period-change` | 460 600 / 243 200 | 200..240 / 270 | 22..25 |
| semaphore a pulse, one take a wake | all pass | `period-change` | 307 100 / 3 600..4 000 | 1600 / 1800 | 24..25 |
| answer from work delayed one tick | all pass | `period-change` | 307 100 / 3 550..3 940 | 230..320 | 1008..1029 |

### The one late read of qt02 (level 2, seed 8)

Shown (from `qt02-d5-l2`'s logs, 40 seeds, 943 reads): only one read is later than 100 us, the next latest is
85. It is 550 us after its instant (one tick of 500 us and the usual 50), on the new grid after the period
command. The lines before it: `17988924 REQ i=17 k=5`, `17989011 REQ i=17 k=6`, `17989034 ANS`, then only
`SAMPLE` lines until `18502557 TEMPRD`: nothing happened for 500 ms before it. Supposed, not shown: the
tickless timer driver, waking in steps of at most 99.9 ms, programmed the last step so close to the deadline
that it was rounded to the next tick.

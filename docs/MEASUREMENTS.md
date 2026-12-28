# QuietTick: reference proof and costs (build steps 2 and 3, runs `qt02-*`)

**Superseded in part.** Step 5 (below, `qt04-*`) changed the draw, so every plan and every log of
`qt02-*` and `qt03-*` belongs to the old draw: do not compare them with `qt04-*`.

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

## Step 5: the stimulus, every wrong firmware, the margins (runs `qt04-*`)

The draw now raises two or three pulses at one instant, 3 or 4 times a run (1000 seeds a level: least
3, median 3, most 4), one of them inside a quiet stretch. `MeterPeer.cs` is unchanged: edges of one
plan time raise the line once and add one each to the register. Model, seeds 1..300: the references
pass all, `count_once_per_interrupt` is caught by `pulse-count` on every seed at both levels
(`tests/test_together.py`).

Images, from commit `949ec47e`, clean tree:

| Tag | Digest | `du -sxm /` | Build, s |
|---|---|---:|---:|
| `qt04-l1` | `sha256:5429d667ce588f29d3806f1844e1b33b999d589762929fca4c7bcdacc62bddf2` | 9060 | 24 |
| `qt04-l2` | `sha256:cbea6ce2870ad027c9a3160c9d02ea01ba06d7cc166806c956796d835bd5c2ff` | 9269 | 141 |

### Reference, seeds 1..10 and 50001..50010 (`qt04-margins-l1`, `-l2`): 20 of 20 pass at each level

| L | Check | Quantity | Limit | Worst (seed) | Margin |
|---|---|---|---:|---:|---:|
| 1 | `answer-deadline` | answer latency | 2000 | 24.0 (50004) | 98.8 % |
| 1 | `temp-grid` | read after its grid point | 2000 | 2.0 (1) | 99.9 % |
| 1 | `temp-grid` | read before its grid point | 600 | 297.0 (3) | 50.5 % |
| 1 | `idle-cost` | instructions a second over the quiet windows | 600000 | 308091.6883 (4) | 48.6 % |
| 1 | `idle-cost` | instructions in the busiest 100 ms | 2000000 | 47615 (50006) | 97.6 % |
| 1 | `idle-cost` | share of the grid reads made | 0.5 | 1.0 (1) | 100.0 % |
| 1 | `run-completes` | processor seconds of a run | 40.0 | 11.386 (50006) | 71.5 % |
| 2 | `answer-deadline` | answer latency | 2000 | 26.0 (1) | 98.7 % |
| 2 | `temp-grid` | read after its grid point | 2000 | 550.0 (8) | 72.5 % |
| 2 | `temp-grid` | read before its grid point | 600 | 0.0 (1) | 100.0 % |
| 2 | `idle-cost` | instructions a second over the quiet windows | 18000 | 4602.0152 (6) | 74.4 % |
| 2 | `idle-cost` | instructions in the busiest 100 ms | 2000000 | 18498 (1) | 99.1 % |
| 2 | `idle-cost` | share of the grid reads made | 0.5 | 1.0 (1) | 100.0 % |
| 2 | `run-completes` | processor seconds of a run | 30.0 | 9.174 (6) | 69.4 % |
| 2 | `period-change` | read after its grid point, either grid | 2000 | 550.0 (8) | 72.5 % |
| 2 | `period-change` | read before its grid point, either grid | 600 | 0.0 (1) | 100.0 % |
| 2 | `pulse-cost` | instructions a pulse in a burst | 5000 | 258.3773 (9) | 94.8 % |

The counted limits are in [margins.json](margins.json). Processor seconds (least, median, most): level 1
10.9, 11.1, 11.4 of 40 (3.5 times the most); level 2 8.1, 8.9, 9.2 of 30 (3.3 times). Seed 1 flown twice
in one batch wrote byte-equal `peer.log` at each level, equal to `qt04-ref-lN`'s.

### Rows (`qt04-matrix-l1`, `-l2a`, `-l2b`, `qt04-added-lN`, `qt04-graded-lN`, `qt04-why-l2`)

`labkit.matrix compare`: level 1 `mutants=19 killed-by-run-check=19 survives=0 mismatch=0`, level 2
`mutants=32 killed-by-run-check=32 survives=0 mismatch=0`; six accepted alternatives a level pass at
seeds 1 and 2. Three level 2 rows were corrected after the flight: with the tick off and a wake about
every millisecond (`msleep1_poller`, `flag_checked_every_1ms`, `print_in_idle_loop`) the reads land
1225, 1949 and 2672 us after the first three instants (`msleep1_poller`, seed 1), so `temp-grid` and
`period-change` fail besides `idle-cost`. The model does not have this.

Graded: reference 21 of 21 and 26 of 26 points; untouched starter 2 (`build`, `trusted-inputs`);
`yield_poller` and `polled_flag` 4 (they pass `build`, `host-tests`, `trusted-inputs`,
`run-completes`), each twice with a drawn seed, 24 to 27 s of wall time.

### Typed lines (`pace.py`), from each level's starter

| Firmware | L1 | L2 |
|---|---:|---:|
| reference | 92 | 10 |
| `answer_in_the_interrupt` | 74 | 20 |
| `one_thread_k_event_abs_sleep` | 82 | 19 |
| `timer_restarted_relative` | 91 | 12 |
| `workqueue_and_msgq` | 96 | 40 |
| `thread_per_source` | 91 | 31 |
| `poll_thread_on_semaphores_k_poll` | 102 | 37 |

## Step 6 (qt06): level 2's second subject, deferred answers, on the trial image `qt06-l2`

Not of record: `qt04-l1/-l2` stay the images of record; level 1's image was not rebuilt.
The model copied into `trusted/model/` is the hub's `l2/` copy from commit `a6c3be5a`; its
repairs are listed in `docs/SPEC-DELTA-qt06.md` row 25. The image `renode-lab/quiettick:qt06-l2`
is from commit `4f66de99`, clean tree, build 33 s:

| Tag | Digest | `du -sxm /` | Build commit |
|---|---|---:|---|
| `qt06-l2` | `sha256:8a273e235d03e45324089f87830be2eb2df06943ff165f5d3be4613a575d7921` | 9269 | `4f66de99` |

The listing (`qt06-list`): the participant surface holds the new `meter.h`, starter stubs and
level 2 `test_pure.c` with 38 cases; no `reference`, `EXPECTED` or `.git-credentials` path
appears in `/workspace/firmware*`, `/workspace/problem*` or `/workspace/renode`; `harness` is
root `700`, and `setpriv` as another user is refused.

### Reference, seeds 1..10 and 50001..50010 (`qt06-ref20`, `--full-output`): 20 of 20 pass

| Check | Quantity | Limit | Worst (seed) | Margin |
|---|---|---:|---:|---:|
| `answer-deadline` | answer latency, us | 2000 | 27 (50010) | 98.7 % |
| `temp-grid` | read after its grid point, us | 2000 | 84 (50010) | 95.8 % |
| `temp-grid` | read before its grid point, us | 600 | 0 | 100 % |
| `idle-cost` | quiet windows together, instr/s | 18 000 | 4733.3 (6) | 73.7 % |
| `idle-cost` | busiest 100 ms, instr | 2 000 000 | 18 510 (50010) | 99.1 % |
| `pulse-cost` | instructions a pulse in a burst | 5000 | 261.1 (9) | 94.8 % |
| `deferred-deadline` | answer after t, us | 1600 | 790 (50006) | 50.6 % |

The deferred answer's offset after `tr + t` over the 40 answers (both requests): least 785,
median 787, most 790 us; request 1 median 787, request 2 median 787.5. All are at or after t
(`defer_min` 785). Processor seconds: least 7.667, median 8.777, most 9.015 of 30 s (3.3 times
the most; 70.0 % margin). 29 of 29 points at seed 1 (`qt06-ref-s1`): build 16.5 s, host 0.1 s,
Renode 6.9 s, evaluation 24.6 s, 924 MiB.

### Accept alternatives (`qt06-variants`, seeds 1 and 2; all pass)

| Alternative | Typed lines (`pace.py`, per file) | Answer after t, us | How it differs |
|---|---|---:|---|
| `defer_relative_work` | 67 (app.conf 1, app.c 43, meter_pure.c 23) | 284..286 | one delayable work item per pending answer, relative `K_MSEC(t)` from the handler; no sorted queue in app.c |
| `defer_one_tick_pad` | 70 (1, 46, 23) | 286..289 | the reference with a one-tick pad |
| `one_thread_k_event_abs_sleep` | 64 (1, 40, 23) | 789..792 | existing alternative carried forward: single `k_event` wait at the earliest of grid and due, no timer object |

Reference typed lines from the level 2 starter: 70 (app.conf 1, app.c 46, meter_pure.c 23).

### The three twin facts (D7)

| Fact | Twin | Model (after repair) | Run |
|---|---|---|---|
| F1: `k_timer` to an absolute tick, answer first byte after that tick's beginning | least 20, median 21, most 23 us over 40 answers (20 seeds) | 21 us (`DEFER_WAKE_US` 0 + `answer_lat` 21; was 14 + 21 = 35) | `qt06-ref20` |
| F2: relative timeout `t` ms scheduled at the parse, `defer_relative_work`: answer - tr - t | least 284, most 286 us; none negative | `defer_one_tick_pad` 287.2..288.4 us (was 301.2..302.4) | `qt06-variants` |
| F3: `k_msleep(1)` poll while pending, quiet windows instr/s | 19 939 (s1), 20 280 (s2) | 19 961 (s1), 20 596 (s2) after `POLL_WAKE_INSTR` 1331 -> 1453 (was 29 566 / 27 106) | `qt06-variants` |

F1 quoted (`reference@s50006`): `7027750 REQ i=5 k=6 b=bb`, `7303540 ANS b=7f03797324000000270534`
(arg 275 ms; 7303540 - 7027750 - 275000 = 790 us).
F2 quoted (`defer_relative_work@s1`): `6448250 REQ i=4 k=6 b=36`, `6775534 ANS b=7f0324852d0000005f0e34`
(arg 327 ms; 6775534 - 6448250 - 327000 = 284 us).
F3 quoted (`defer_poll_1ms@s1`): `6598250 REQ i=5 k=6 b=ee`, `6941736 ANS b=7f037f342d0000005f0e55`
(arg 340 ms; 6941736 - 6598250 - 340000 = 3486 us, 1886 us after t + w); failure text
`seed 1, request 5: deferred answer 1886 us after t+w (limit 1600 us ...)` and
`seed 1, 19939 instructions a second over the quiet windows, limit 18000 ...`. Seed 2:
`7058148 ANS b=7f032b89260000003ef77f` after `6785250 REQ i=4 k=6 b=fa` (1898 us after t),
`7271233 ANS` after `6935250 REQ i=5 k=6 b=68` (2983 us after t), idle 20 280/s.

`defer_poll_1ms` is late because its parse waits for the next `k_msleep(1)` wake (three ticks
after the tick it was called in) and its due tick is counted from there; the model now does
the same. Only where that polling fills enough of a kept quiet window does `idle-cost` also
fail: twin seed 5 (`qt06-poll5`) has idle 17 211/s and fails only `deferred-deadline`
(`2459 us` after t, 859 us after t + w); the study's `idle-cost` share is 0.500 (base 1) and
0.520 (base 50001).

### Pad 0 and the starter (`qt06-variants`)

- `defer_no_tick_pad`, seeds 1 and 2: fails only `deferred-deadline`, early by 214 and 212 us
  (`6775036 ANS` after `6448250 REQ i=4` arg 327: `deferred answer 214 us before t`).
- starter, seeds 1 and 2 (`QT_RUN_ANYWAY=1`): fails `host-tests`, `answers`, `deferred-deadline`,
  `pulse-count`, `temp-value`, `idle-cost`, `period-change`; its six run checks are the model's
  starter set. Example text: `seed 1, request 4: no answer to its last byte (limit 2000 us,
  peer.log 6448250 us)`.

### Study after the repairs

`seeds 1..200, wall 60 s` and `seeds 50001..50200, wall 49 s` (`--jobs 2`): references pass
1.000; level 2 margins `deferred answer after t, us limit 1600 reference worst 789.4 / 789.1
margin 50.7 %` and `quiet windows together, instr/s limit 18000 reference worst 5154.0 / 4976.4
margin 71.4 % / 72.4 %`; every wrong row caught 1.000, with `defer_poll_1ms` `caught 1.000
idle-cost 0.500 / 0.520 + deferred-deadline`; `defer_no_tick_pad` early >100 us; starter fails
the same six checks 1.000. Level 1 plans of seeds 1..20 stayed byte-equal to `8fe434aa`.

## Step 7 (qt07): level 2's deferred answer, rebased rows, images and gate

Committed before the flights: `docs/qt07-prediction.md` (`13b5cc8c`, 12:18:37), the rebased
and new rows with EXPECTED (`879a5e8d`, 12:28), the statement and hints (`9d96d40c`, 12:29).
The first images `qt07-l1/-l2` were built from `9d96d40c`; their margin runs used up to
12.131 s (L1) and 11.265 s (L2) of the 40 s / 30 s budgets, less than three times, so the
budget became 50 s at both levels (`f386afe8` 40 s, `c8af3dd2` 50 s) and the images of record
are the clean rebuilds `qt07d-l1/-l2` from `c8af3dd2` (nothing that goes into the images
changed after it except the margins tool and tests).

| Tag | Digest | `du -sxm /` | Build, s | Commit |
|---|---|---:|---:|---|
| `qt07d-l1` | `sha256:ee0cad20a6e2819f7058501da1022a994a4d599db620e5bd9041fc930f9a084f` | 9060 | 161.9 | `c8af3dd2` |
| `qt07d-l2` | `sha256:47ee5305f3d7e0e5ebd6251f10965feb6ff43cf7b3244dce693331c325e4fe1a` | 9269 | 25.0 | `c8af3dd2` |

Both build records are clean (`"dirty": false`, revision `c8af3dd20716402445dbb7cc0dc41b10f035fc87`).
The listings (`qt07-listd-l1`, `-l2`, 5.3 s each): the participant surface is the level's starter
tree, `problem_seed`, `problem`, `renode/README.md`, `scripts/entrypoint.sh`; no `reference`,
`EXPECTED`, alternative, mutation, `.git-credentials` or `meter.py` path appears under
`/workspace/firmware*`, `/workspace/problem*` or `/workspace/renode`; `harness` is root `700` and
a read as uid 65534 is refused; the level 2 statement has 113 lines and 2 mentions of
`deferred-deadline`; level 1 has 129 lines. The starter md5s are `93affdc6...` / `10c290cd...`
/ `037952b6...` at level 1 and `d8eb6d8f...` / `e88ee540...` / `0d83cf73...` at level 2, none
equal to any reference, alternative or mutant app/pure/config.

References alone (`qt07-refd-l1`, `-l2`): both pass at seed 1 (29 s and 26 s).

### Reference, seeds 1..10 and 50001..50010 (`qt07-marginsd-l1`, `-l2`, `--full-output`): 20 of 20 pass

| L | Check | Quantity | Limit | Worst (seed) | Margin |
|---|---|---|---:|---:|---:|
| 1 | `answer-deadline` | answer latency, us | 2000 | 24 (50004) | 98.8 % |
| 1 | `temp-grid` | read after its grid, us | 2000 | 2 (1) | 99.9 % |
| 1 | `temp-grid` | read before its grid, us | 600 | 297 (3) | 50.5 % |
| 1 | `idle-cost` | quiet windows, instr/s | 600 000 | 308 091.7 (4) | 48.6 % |
| 1 | `idle-cost` | busiest 100 ms, instr | 2 000 000 | 47 615 (50006) | 97.6 % |
| 1 | `run-completes` | processor seconds | 50 | 11.468 (50007) | 77.1 % |
| 2 | `answer-deadline` | answer latency, us | 2000 | 27 (1) | 98.7 % |
| 2 | `temp-grid` | read after its grid, us | 2000 | 84 (6) | 95.8 % |
| 2 | `temp-grid` | read before its grid, us | 600 | 0 (1) | 100 % |
| 2 | `idle-cost` | quiet windows, instr/s | 18 000 | 4 733.3 (6) | 73.7 % |
| 2 | `idle-cost` | busiest 100 ms, instr | 2 000 000 | 18 510 (1) | 99.1 % |
| 2 | `run-completes` | processor seconds | 50 | 9.782 (50005) | 80.4 % |
| 2 | `period-change` | read after its grid, us | 2000 | 84 (6) | 95.8 % |
| 2 | `period-change` | read before its grid, us | 600 | 0 (1) | 100 % |
| 2 | `pulse-cost` | instructions a pulse | 5000 | 261.1 (9) | 94.8 % |
| 2 | `deferred-deadline` | deferred answer after t, us | 1600 | 790 (50006) | 50.6 % |

The counted limits are in [margins.json](margins.json); the deferred early side is counted
(limit 0 us, worst 0, five solutions: `answer_in_the_interrupt`, `defer_one_tick_pad`,
`defer_relative_work`, `one_thread_k_event_abs_sleep`, `workqueue_and_msgq`). Smallest margin:
level 1 48.6 % (`idle-cost`, seed 4), level 2 50.6 % (`deferred-deadline`, seed 50006). None
is under 25 %. Processor seconds (least, median, most): level 1 10.317 / 10.791 / 11.468 of
50 s (4.36 times the most); level 2 7.806 / 9.394 / 9.782 of 50 s (5.11 times). Seed 1 flown
twice in one batch wrote byte-equal `peer.log` at each level (`reference@s1` and
`reference@s1-again`, 24 697 and 23 609 bytes).

### Matrices and graded rows on qt07d-l1/-l2

`labkit.matrix compare --expected trusted/mutations/EXPECTED --level N` on the qt07d runs:
level 1 (`qt07-matrixd-l1`, `qt07-graded-l1d`): `MATRIX mutants=19 killed-by-run-check=19
host-suite-only=0 survives=0 equivalent=0 not-required=0 not-applicable=0 host-only=0
red-team=3 solution=8 harness=0 mismatch=0 OK`. Level 2 (`qt07-matrixd-l2a`, `-l2b`,
`qt07-graded-l2d`): `MATRIX mutants=41 killed-by-run-check=41 host-suite-only=0 survives=0
equivalent=0 not-required=0 not-applicable=0 host-only=0 red-team=3 solution=10 harness=0
mismatch=0 OK`. No row was declared with a class and none survives. Level 1 rows all did what
they did on qt04-l1 (its patches and reference are unchanged).

Seven level 2 rows differed from EXPECTED as first written (written from the model before the
flight); all seven are model predictions wrong against the design record, and the EXPECTED
lines carry the corrected check sets and a `note=corrected after the flight: ...` with the
cause in `docs/SPEC-DELTA-qt07.md` row 35. Quotes from the logs: `grid_timer_restarted_on_wake`
seed 1 request 4 deferred answer `10229570 ANS b=7f032485...` against model `6776037.26`
(3 454 320 us after t); `defer_blocks_other` seed 2 misses grid point `7202007` and reads at
`7391057 TEMPRD` against model `7201531.28`; `msleep1_poller`, `flag_checked_every_1ms` and
`print_in_idle_loop` read `5404750 TEMPRD`, `5404718 TEMPRD`, `5404195 TEMPRD` for grid point
`5402007/5402008` (2.7 ms late) against model `5401526.96`, `5401748.00`, `5401526.96` (the
tickless clock falls behind with a ~1 ms wake loop); `flag_then_fixed_sleep` idle 17 087 /
17 035 instr/s against model 19 464 / 19 837 (limit 18 000), so it passes `idle-cost`;
`answer_before_complete` sends each frame twice (`2458143 ANS` and `2458225 ANS` both
`7f01230b...`, `6776039` and `6776051 ANS` both `7f032485...`) so request 5 is reported
240 031 us (seed 2: 232 922 us) early. No model change was made after the images were built;
the five model faults (no drift at frequent wakes, blocking not stopping grid reads, restart
not touching the deferred timer, high 100 ms idle estimate, one frame not two) are owed in
`docs/SPEC-DELTA-qt07.md` row 35.

On-target mutants: host suite passes both (`test_mutations.py`); `defer_ignores_cmd3_on_target`
fails `answers`, `deferred-deadline`, `pulse-count`, `temp-value` at seeds 1 and 2;
`change_loses_a_point_on_target` fails `period-change` at both seeds.

Accepted alternatives at level 2 (both seeds pass; typed lines from the level 2 starter by
`pace.py`): reference 70 (46/23/1); `defer_relative_work` 67 (43/23/1); `defer_one_tick_pad`
70 (46/23/1); `one_thread_k_event_abs_sleep` 64 (40/23/1); `answer_in_the_interrupt` 76
(52/23/1); `timer_restarted_relative` 76 (52/23/1); `thread_per_source` 86 (62/23/1);
`workqueue_and_msgq` 92 (68/23/1); `poll_thread_on_semaphores_k_poll` 94 (70/23/1).

Graded rows (`qt07-graded-l1d`, `-l2d`, wall 151.8 s and 140.7 s): reference-graded passes
10/10 checks (21/21 points) and 13/13 (29/29), drawn seeds; untouched starter fails
`host-tests` only (`9 of 44 cases right` L1, `49 of 74 cases right` L2), 2 points of 10 / 21
(9.5 %) and 2 of 13 / 29 (6.9 %); `yield_poller-graded@a/@b` and `polled_flag-graded@a/@b`
each fail every run check (4 points: `build`, `host-tests`, `trusted-inputs`,
`run-completes`; 4/21 = 19.0 % and 4/29 = 13.8 %), 22 to 27 s wall, seed text e.g.
`seed 238029581, request 0: no answer to its last byte (limit 2000 us, peer.log 1296200 us)`.

Superseded runs (earlier images; kept under `~/lab-runs/qt07/`): `qt07-ref-l1/-l2`,
`qt07-list-l1/-l2`, `qt07-margins-l1/-l2` on `qt07-l1/-l2`; `qt07-refb-l1/-l2`,
`qt07-listb-l1/-l2`, `qt07-marginsb-l1/-l2` on `qt07b-l1/-l2` (budget 40 s L2); `qt07c-l1`
was a dirty build; `qt07-precompile` compiled the 41 patches, 8 alternatives and reference
(50 of 50 `rc=0`, 0 warnings) before the first image. The runs of record are `qt07-refd-l1/-l2`,
`qt07-listd-l1/-l2`, `qt07-marginsd-l1/-l2`, `qt07-matrixd-l1`, `qt07-matrixd-l2a/-l2b`,
`qt07-graded-l1d/-l2d` on `qt07d-l1/-l2` digest `ee0cad20...` / `47ee5305...`.

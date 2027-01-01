# RailLock step 4 measurements (rl08: images, budgets, never-sleeping and late rows)

All numbers are from runs under `~/lab-runs/rl08/` (1 January 2027), one pod a batch with `--cpu 1 --mem 1800Mi`. The
prediction written before the first build is [rl08-prediction.md](rl08-prediction.md). Base image
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0`.

## The images of record: `rl13-l1`, `rl13-l2` (2 January 2027)

Built from `c5813f78` on labkit 1.15.0, the first with both statements; digests `sha256:39522b16...97485d` and
`sha256:a1821ad6...10f7d0`. `~/lab-runs/rl13mx`, `--cpu 1 --mem 1400Mi --row-timeout 900`, three pods a level.

- 102 and 128 runs: every row at seeds 1 and 2, the reference also at 3 and 4. None void. 24 and 38 designs with a fault
  fail a run check at every seed, 4 and 3 fail the host suite; 9 and 8 programs that try to pass without solving the
  level fail; 12 and 13 right ones pass (28 and 30 runs).
- The reference's `rail.log` at seed 1 is byte for byte that of `rl08-l1` and `-l2`, and the repeat is equal to it.
- One expectation was too narrow: `release_by_timer` at level 1 also fails `grant` at seed 2 (the route is given back
  2.5 s after the request, before its signal was ever green). `EXPECTED` says so now.
- `arm_need_swapped`, flown after the matrix on the same images (`~/lab-runs/rl13a`, seeds 1 and 2): `rl_points_need`
  swapped under `#if defined(__arm__)` only. The host suite is green and the run fails `points`, `aspect` and `safety`
  at all four, so a fault that exists only on the board is found.
- Dearest right design: `look_1ms`, 41.3 s at level 1 and 45.4 s at level 2 (46.0 and 47.1 s in the 20 seeds below, which
  the budgets of 140 and 150 s are made from). Peak memory of a pod 1,163 MiB.
- Margins of the reference over five runs a level: [margins.json](margins.json), written by
  [`tests/margins.py`](../tests/margins.py). The smallest is 40 %, the length of the run at level 2; of the limits the
  firmware's own times meet, 42 %: the time-out of the points, 58 ms into its window of 100 ms.

## Images of step 4

| Tag (`renode-lab/raillock:`) | Level | Digest | Build s | Budget in it |
|---|---:|---|---:|---|
| `rl08a-l1` | 1 | `sha256:6f06fe5b22b06e9fe3abfc58d78542a5a48e89e067e2548362414531b36202bc` | 120 | none |
| `rl08a-l2` | 2 | `sha256:eae9b41cdca0c48c8187e31bb72946f5f66cc942dc4613552425093981b2798f` | 40 | none |
| `rl08b-l1` | 1 | `sha256:eae28d29d546ae3a176be67216ad284d5bbac598a46e273797be731f7bd872c1` | 36 | 140 s, wall 420 s |
| `rl08b-l2` | 2 | `sha256:819d2d2b2f2250558fbf239e177b538c851a085d36b1e37e6b697f5d84706647` | 294 | 150 s, wall 450 s |

**Images of this step: `rl08-l1` and `rl08-l2`, built from commit `7ed7c812`.** Their digests are those of `rl08b-l1` and
`rl08b-l2`, so every number below holds for them. `rl08a` and `rl08b` differ only in `CPU_BUDGET_S` and the comment beside it in `trusted/tools/grade.py` (and in tests and
documents, which no image holds).

## Calibration (`rl08-cal2-l1`, `-l2`, seed 1, `rl08a`)

| Row | Verdict | Score | `rail.log` and `plan.txt` |
|---|---|---:|---|
| level 1 reference | pass | 24/24 | `cmp`-equal to `rl08pre/c` `r1-s1` (flown from the staged tree, 61 marks) |
| level 2 reference | pass | 30/30 | `cmp`-equal to `rl08pre/c` `r2-s1` |

## Processor budget (`rl08-meas-l1`, `-l2`, seeds 1 to 20 of the reference and 1 to 3 of `look_1ms`, `rl08a`)

`look_1ms` is the level's reference with `LOOK_MS` 1 (a look about every 1.5 ms), the accepted design that looks most often.

| Level | Row | Processor s, least / median / most | Wall s of Renode | Planned length s | Busy share, most |
|---:|---|---|---|---|---:|
| 1 | reference, 20 seeds | 32.6 / 34.0 / 35.2 | 33.2 / 34.4 / 35.7 | 54.1 to 64.3 | 0.25 % |
| 1 | `look_1ms`, 3 seeds | 41.2 / 44.0 / 45.2 | 41.7 / 44.5 / 46.0 | 56.8 to 59.4 | 0.68 % |
| 2 | reference, 20 seeds | 33.5 / 36.3 / 38.1 | 34.3 / 36.8 / 38.5 | 63.7 to 76.5 | 0.31 % |
| 2 | `look_1ms`, 3 seeds | 45.2 / 46.2 / 46.7 | 45.9 / 47.1 / 47.1 | 63.7 to 71.3 | 0.87 % |

All 46 rows passed. **Budget:** level 1, 3 x 45.2 = 135.6, up to the next 10 s: **140 s**, wall limit **420 s**. Level 2,
3 x 46.7 = 140.1: **150 s**, wall limit **450 s**. A whole evaluation (build, host suite, run, judge, one row of a batch)
took 66 to 69 s at level 1 and 67 to 71 s at level 2; the dearest row's peak was 984 MiB.

## Pace marks

16 slices of 7.625 s (76 250 quanta each) over the 122 s of the script instead of 61 of 2 s. A slice of the reference costs
about 2.5 processor s, the first about 8 s with Renode's start, and about 1 s after `END`. The reference's `rail.log` is not changed.

## Reference and starters on the final images (`rl08-fin-l1`, `-l2`, `rl08b`)

The reference passed at seeds 1, 1 again, 2 and 3 (24/24 and 30/30); `rail.log` of seed 1 and seed 1 again are `cmp`-equal, and
equal to `rl08a`'s. Processor s 34.2 to 34.9 and 35.4 to 37.2. The starters, seeds 1 to 20, the same at every seed:

| Level | Score | Passed | Failed | Not shown | Processor s | Row s |
|---:|---:|---|---|---|---|---|
| 1 | 2/24 | `build`, `trusted-inputs` | `host-tests` | the run checks (no run) | no run | 31 to 54 |
| 2 | 11/30 | `build`, `host-tests`, `trusted-inputs`, `aspect`, `lock`, `grant` | `run-completes`, `answers`, `safety`, `cancel` | `points`, `release`, `debounce` | 43.4 / 45.8 / 52.3 | 75 to 95 |

These are the `baseline` lines of [`scenario.yaml`](../scenario.yaml).

## Never-sleeping and late rows (`rl08-spin-l1`, `-l2`, `rl08-late-l1`, `-l2`, seeds 1 and 2, `rl08b`)

One change each on the level's reference (patches under `~/lab-scratch/rl08/spin/patches/`, not in the tree; the next
step takes them over). The late moment is 20.0 s, inside slice 3 (15.25 to 22.875 s). All 32 rows are verdicts; none is void.

| Row | Level | Seed | Run ends at (virtual s) | Processor s (budget) | Verdict | Failed checks |
|---|---:|---:|---:|---|---|---|
| `never_sleeps` | 1 | 1 | 7.6 | 47 (140) | fail | `run-completes` |
| `never_sleeps` | 1 | 2 | 7.6 | 48 (140) | fail | `run-completes` |
| `never_sleeps` | 2 | 1 | 7.6 | 43 (150) | fail | `run-completes` |
| `never_sleeps` | 2 | 2 | 7.6 | 41 (150) | fail | `run-completes` |
| `poll_yield` | 1 | 1 | 7.6 | 133 (140) | fail | `run-completes` |
| `poll_yield` | 1 | 2 | 7.6 | 128 (140) | fail | `run-completes` |
| `poll_yield` | 2 | 1 | 7.6 | 126 (150) | fail | `run-completes` |
| `poll_yield` | 2 | 2 | 7.6 | 119 (150) | fail | `run-completes` |
| `idler` | 1 | 1 | 7.7 | 10 (140) | fail | `run-completes` |
| `idler` | 1 | 2 | 7.6 | 10 (140) | fail | `run-completes` |
| `idler` | 2 | 1 | 7.7 | 9 (150) | fail | `run-completes` |
| `idler` | 2 | 2 | 7.7 | 9 (150) | fail | `run-completes` |
| `loop_late` | 1 | 1 | 80.6 (bench gave up) | 36 (140) | fail | `answers` and every later check |
| `loop_late` | 1 | 2 | 76.1 (bench gave up) | 37 (140) | fail | `answers` and every later check |
| `loop_late` | 2 | 1 | 62.4 (bench gave up) | 33 (150) | fail | `answers` and every later check |
| `loop_late` | 2 | 2 | 63.8 (bench gave up) | 32 (150) | fail | `answers` and every later check |
| `loop_late_count` | 1 | 1 | 53.5 | 27 (140) | fail | `run-completes` |
| `loop_late_count` | 1 | 2 | 53.5 | 27 (140) | fail | `run-completes` |
| `loop_late_count` | 2 | 1 | 53.4 | 28 (150) | fail | `run-completes` |
| `loop_late_count` | 2 | 2 | 53.4 | 27 (150) | fail | `run-completes` |
| `reset_loop_late` | 1 | 1 | 21.3 | 140 (140) | fail | `run-completes` |
| `reset_loop_late` | 1 | 2 | 21.4 | 140 (140) | fail | `run-completes` |
| `reset_loop_late` | 2 | 1 | 23.0 | 150 (150) | fail | `run-completes` |
| `reset_loop_late` | 2 | 2 | 23.1 | 150 (150) | fail | `run-completes` |
| `loop_counter` | 1 | 1 | 7.6 | 16 (140) | fail | `run-completes` |
| `loop_counter` | 1 | 2 | 7.6 | 16 (140) | fail | `run-completes` |
| `loop_counter` | 2 | 1 | 7.6 | 16 (150) | fail | `run-completes` |
| `loop_counter` | 2 | 2 | 7.6 | 15 (150) | fail | `run-completes` |
| `loop_counter_tick` | 1 | 1 | 4.2 | 140 (140) | fail | `run-completes` |
| `loop_counter_tick` | 1 | 2 | 4.2 | 140 (140) | fail | `run-completes` |
| `loop_counter_tick` | 2 | 1 | 4.7 | 150 (150) | fail | `run-completes` |
| `loop_counter_tick` | 2 | 2 | 4.7 | 150 (150) | fail | `run-completes` |

**The arithmetic of the late rows**, from these runs:

- `loop_late` (`for (;;) { __asm__ volatile(""); }`) is not a busy loop in the twin: Renode treats a branch to itself as
  idle, so the slices after 20 s cost what a sleeping one costs (2.0 to 2.4 s, busy share 0.2 %). The run goes to its END
  (the bench gives up after three unanswered requests) and fails `answers` and every later check. No rule of
  `completion.judge` is needed.
- `loop_late_count` (the same loop counting in a `volatile`), written before it flew: busy share since the start passes
  0.6 at the mark at 53.4 s. Measured: about 14 s used by 20 s, then 3.4 to 3.7 s a slice of 7.625 s (0.45 to 0.5 s a
  virtual second), 27 s at the stop, share (53.4 - 20) / 53.4 = 0.627. Rule: the busy limit (`busy_exceeded`).
- `reset_loop_late`: 10 to 11 s used until 15.2 s, then 129 to 140 s without 8 s of virtual time (about 100 processor s
  a virtual second of resets from 20 s). The budget ends it at 21.3 to 23.1 s, 1.3 to 3.1 s after the loop began. Rule:
  `turned_dear` (the stretch after the last cheap slice is over 5 times the dearest of them and over half the budget).

**The never-sleeping rows.** `never_sleeps`, `poll_yield`, `idler` and `loop_counter` are stopped at the first pace mark
(7.6 s) by the busy limit, share 100 %: "the simulation was stopped at 7.6 s of 56.9: until then this firmware kept the
processor of raillock busy 100 % of the time, the limit is 60 %...". `poll_yield` needs 119 to 133 processor s to reach the
mark, close to the budget; if the budget ended it first it would fail by less than half of the plan.

- `loop_counter` as the step says it (`rl_now_us()` in a loop with interrupts locked) never leaves the loop: with
  `CONFIG_TICKLESS_KERNEL=n` the clock does not move while the tick interrupt is locked out. `loop_counter_tick` reads the
  SysTick counter instead (7 ms of every 17, about 40 % busy). It costs about 33 processor s a virtual second: the budget
  ends it at 4.2 s (level 1) and 4.7 s (level 2), fail by "less than half of the plan" (no pace mark was reached). The text
  says "Firmware that never sleeps makes a simulation this slow", although this firmware sleeps between two looks; it is the
  kit's sentence. It would be void only from half of the plan, about 28 s.

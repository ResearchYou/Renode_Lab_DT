# MeterLink: image measurements (lk07)

All numbers are from runs under `~/lab-runs/lk07/` (pod scripts and pack under `~/lab-scratch/lk07/`).
The candidate images were `renode-lab/meterlink:lk07c-l1` / `lk07c-l2`; the images of record of this
step are `lk07d-l1` / `lk07d-l2`, built after the budgets were set. The prediction written before
the first build is `docs/lk07-prediction.md`; where it was wrong is in `docs/SPEC-DELTA-lk07.md`.

## Images

| Level | Tag | Digest | Build seconds | Unpacked root (`du -sb /`, excl. /proc /sys /dev /run) | `/workspace` bytes | From |
|---:|---|---|---:|---:|---:|---|
| 1 | `renode-lab/meterlink:lk07d-l1` | `sha256:df417eb4d2f403483ab97aa7037669e43a3271cb979a71c2ca350a0d017e573d` | 58.3 | 9,395,991,683 (8.9G) | 163,732 | build `20261230T055430Z`; `lk07-size-l1` |
| 2 | `renode-lab/meterlink:lk07d-l2` | `sha256:fc66920f3d64513afa11830e7c5babea42564b094e365ff8fe14cc401081bea5` | 59.2 | 9,396,007,906 (8.9G) | 179,954 | build `20261230T055430Z`; `lk07-size-l2` |

The candidate builds `lk07c-l1` (`sha256:d28096a2cee9e916753dad7b251921d20c67730bc79c013625cb6f163e59824a`)
and `lk07c-l2` (`sha256:f6b0d2e7ef9f1183cd3331aed849881a508e78877dfc4df05e885139521ec11a`) took 61.5 and
60.6 s. Base tag: `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.0`. The build
compiles `harness/renode/ReaderPeer.cs` once (`READERPEER-OK`).

## Calibration (before any other row)

| Row | Pod | Exit | Verdict | Detail |
|---|---|---:|---|---|
| level 1 reference, level 1, seed 1 | `lk07-cal-l1-ref` | 0 | pass, 22/22, 10/10 checks | none |
| untouched level 1 starter, seed 1 | `lk07-cal-l1-starter` | 1 | fail, 2/22, 2/10 checks | `host-tests`: "286 of 351 cases right"; 7 run checks `not run` |
| level 2 reference, level 2, seed 1 | `lk07-cal-l2-ref` | 0 | pass, 44/44, 18/18 checks | none |

## Reference, candidate `lk07c-*`, seeds 1 to 20 (20 of 20 pass each level)

| Level | Pod | Processor seconds min / median / max (Renode) | Renode wall min / median / max | Whole evaluation wall min / median / max | Virtual s | Pod peak memory |
|---:|---|---:|---:|---:|---:|---:|
| 1 | `lk07-ref-l1-20` | 6.026 / 6.107 / 6.180 | 5.724 / 5.726 / 5.827 | 23.245 / 23.401 / 23.710 s | 7.7..7.9 | 920.8 MiB (965,496,832 B) |
| 2 | `lk07-ref-l2-20` | 11.011 / 11.392 / 12.323 | 9.943 / 10.247 / 11.051 | 27.615 / 27.982 / 29.378 s | 32.9..34.3 | 927.0 MiB (972,025,856 B) |

Budget arithmetic (three times the most processor seconds over seeds 1 to 20, rounded up to the next
10 s):

| Level | Most (s) | 3x (s) | `CPU_BUDGET_S` | Ratio budget / most |
|---:|---:|---:|---:|---:|
| 1 | 6.180 | 18.540 | **20** | 3.24 |
| 2 | 12.323 | 36.969 | **40** | 3.25 |

**Level 1 is 30 s in `grade.py`, not the 20 s of this table** (changed at the review, after the
rows below). A level 1 firmware that is correct and never sleeps used 17.771, 17.807, 18.518 and
19.243 s in four runs, which is 89 to 96 % of 20 s: the same firmware would pass on a quiet node and
be stopped on a busy one. At 30 s the worst of the four is 64 % of the limit and the reference 21 %.
Level 2 stays 40 s: there the never-sleeping firmware is stopped at a tenth of the plan, far from
the limit on the other side. The rows in this file that name a 20 s budget were flown on `lk07d-l1`
before the change; the rows of the images of record are in the last section.

`WALL_LIMIT_S` stays 120 s. Renode real-time factor (virtual / Renode wall) is about 1.38 at level 1
and 3.28 at level 2.

## Reference on the images of record `lk07d-*`, seeds 1 to 3, and the pair

`lk07-final-l1`: `d-l1-s1`, `d-l1-s1-again`, `d-l1-s2`, `d-l1-s3` all pass 22/22 (exit 0), Renode
processor 6.048..6.107 s, whole evaluation 23.423..23.500 s, pod peak 898.1 MiB.
`lk07-final-l2`: `d-l2-s1`, `d-l2-s1-again`, `d-l2-s2`, `d-l2-s3` all pass 44/44 (exit 0), Renode
processor 11.183..11.586 s, whole evaluation 27.525..28.224 s, pod peak 893.9 MiB.

Pair checks (same seed 1 twice in one pod, `cmp` of the two `reader.log`): `PAIR_L1_CMP_EQ` and
`PAIR_L2_CMP_EQ` (both equal byte for byte).

## `reader.log` against lk06's

`cmp` exit 0 for all four: `lk07-ref-l1-20` seed 1 and seed 2 equal `lk06-p4l1` `l1s1` (485 lines) and
`l1s2` (481 lines); `lk07-ref-l2-20` seed 1 and seed 2 equal `lk06-p4l2` `l2s1` (6149 lines) and
`l2s2` (5092 lines).

## Untouched starter of the image, graded, seeds 1 to 20 per level

| Level | Pod rows | Result on every seed | Score | Passed | Failed | Not run |
|---:|---|---|---|---|---|---:|
| 1 | `lk07-batch-l1` `starter-l1-s1..s20` | fail, exit 1 | 2/22 | `build`, `trusted-inputs` | `host-tests` | 7 |
| 2 | `lk07-batch-l2` `starter-l2-s1..s20` | fail, exit 1 | 2/44 | `build`, `trusted-inputs` | `host-tests` | 15 |

`scenario.yaml` declares the same baseline on every seed:

```yaml
baseline:
  1: [build, trusted-inputs]
  2: [build, trusted-inputs]
```

## Level 2 starter with `ML_RUN_ANYWAY=1`, seeds 1 to 20 (passes of 20)

Pod `lk07-batch-l2` rows `anyway-l2-s1..s20`, all 20 judged `fail`:

| Check | Passes of 20 | Check | Passes of 20 |
|---|---:|---|---:|
| build | 20 | long | 0 |
| host-tests | 0 | frame-size | 0 |
| trusted-inputs | 20 | window-limit | 20 |
| run-completes | 20 | window-used | 0 |
| framing | 20 | not-ready | 0 |
| connect | 20 | retransmit | 0 |
| reads | 20 | once | 20 |
| split | 20 | idle-end | 0 |
| sequence | 0 | ignores | 20 |

## Never-sleeping firmware (D6), reference with `ml_byte_get(..., 0)`

Patched copies in `~/lab-scratch/lk07/pack/spin-l1` and `spin-l2`.

| Level | Seed | Pod / row | Where stopped | Verdict | Reason text | Renode wall / eval wall | Pod peak memory |
|---:|---:|---|---|---|---|---|---:|
| 1 | 1 | `lk07-spin-l1` `spin2-l1-s1` | not stopped; reached 7.9 s of 7.9 s | **pass**, 22/22, exit 0 | `run-completes`: "Renode reached 7.9 s"; Renode 17.807 s CPU under the 20 s budget | 17.074 s / 34.936 s | 883.6 MiB |
| 1 | 2 | `lk07-spin-l1` `spin2-l1-s2` | not stopped; reached 7.9 s of 7.9 s | **pass**, 22/22, exit 0 | `run-completes`: "Renode reached 7.9 s"; Renode 17.771 s CPU under the 20 s budget | 17.076 s / 34.756 s | 883.6 MiB (pod) |
| 2 | 1 | `lk07-spin-l2` `spin2-l2-s1` | about 3.2 s of 34.3 s (< half) | **fail**, exit 1, 3/44, `run-completes` failed, 14 checks not run | "the simulation was stopped at about 3.2 s of 34.3 s: with this firmware it used 40 s of processor time, the limit is 40 s. Firmware that never sleeps makes a simulation this slow." | 38.889 s / 56.466 s | 870.5 MiB |
| 2 | 2 | `lk07-spin-l2` `spin2-l2-s2` | about 3.2 s of 33.8 s (< half) | **fail**, exit 1, 3/44, `run-completes` failed, 14 checks not run | "the simulation was stopped at about 3.2 s of 33.8 s: with this firmware it used 40 s of processor time, the limit is 40 s. Firmware that never sleeps makes a simulation this slow." | 38.889 s / 56.212 s | 870.5 MiB (pod) |

The first flights in `lk07-batch-l1` (`spin-l1-s1/s2`: pass, CPU 18.518 / 19.243 s) and
`lk07-batch-l2` (`spin-l2-s1/s2`: fail `run-completes`, stopped at about 3.1 s of 34.3 / 33.8 s, Renode
wall 38.991 / 38.998 s, pod peak 910.8 MiB) gave the same verdicts.

## Listings from inside the final images (step 7)

`lk07-final-l1` `listings-l1.txt`: 27 files under `/workspace` outside `harness/` (the listing file
itself is one of them): 11 in `firmware/` (including `firmware/tests/`), 11 in `firmware_seed/`, 2 in
`problem_seed/` (`.gitkeep`, `problem.md`), `renode/README.md`, `scripts/entrypoint.sh`, the listing.
`uid 61234` can read 0 files under `/workspace/harness` (`ls: cannot open directory
'/workspace/harness': Permission denied`); as root it holds 23 files. `find / -name .git-credentials`
prints nothing. `find /workspace -path '*reference*'` prints nothing; `grep "the meter at level"`
outside harness prints nothing. Starter heads: `Yours to write`; 0 `TODO(level 2)` lines.

`lk07-final-l2` `listings-l2.txt`: 26 files (25 without the listing): 11 in `firmware/`, 11 in
`firmware_seed/`, 1 in `problem_seed/` (`problem.md`), `renode/README.md`, `scripts/entrypoint.sh`.
`uid 61234` reads 0 files under `/workspace/harness`; root sees 25 files. No `.git-credentials`, no
`*reference*` path. Starter heads: `/* MeterLink: the meter at level 1, "frames and answers"
(reference).` (the level 2 starter is the level 1 reference plus TODO lines), 13 `TODO(level 2)`
lines in `meterlink.c` and 2 in `ml_frame.c`. `harness/level` holds `LEVEL` and
`firmware/src/{meterlink.c,ml_frame.c}` for level 2; level 1 only `LEVEL`.

## Tests

`TMPDIR=$HOME/lab-scratch/lk07/tmp`, `pt-wait.sh`, one process, `-p no:cacheprovider`, `python -B`:
`544 passed in 20.97s` (530 before; +8 in `tests/test_image_layout.py`, +4 in
`tests/test_scenario_yaml.py`, +2 in `tests/test_grade.py`).
## Images of record, built at the review from an export of commit `c2a02957`

The worker's `lk07d-*` images hold a 20 s level 1 budget and are candidates. The images of record
were built with `lab build` from `git archive c2a02957` (without `.git-credentials`):

| Level | Tag | Digest | Build seconds |
|---:|---|---|---:|
| 1 | `renode-lab/meterlink:lk07-l1` | `sha256:fa3f9781754b24676b0085d3182c66f8f25e4ddf5f0a6f7d0708d09ac8879fc1` | 56.9 |
| 2 | `renode-lab/meterlink:lk07-l2` | `sha256:8ff64ea927b341a9b8b386f4370874a966c974014d26e14d3c741a81a1447e1a` | 56.1 |

One pod per image, 2 CPUs (`lk07-review-l1`, `lk07-review-l2` under `~/lab-runs/lk07/`):

| Row | Level 1 (budget 30 s) | Level 2 (budget 40 s) |
|---|---|---|
| untouched starter, seed 1 | fail, exit 1, 2/22, `host-tests` failed, 7 not run | fail, exit 1, 2/44, `host-tests` failed, 15 not run |
| reference, seeds 1, 1 again, 2, 3 | pass 22/22 four times; processor 5.94..6.23 s; evaluation 22.7..23.6 s | pass 44/44 four times; processor 11.49..11.69 s; evaluation 28.0..28.3 s |
| seed 1 twice, `cmp` of `reader.log` | equal | equal |
| seed 1 against lk06's `reader.log` | equal (also seed 3) | equal |
| never-sleeping, seeds 1 and 2 | pass 22/22; processor 17.57 and 17.55 s, 59 % of the budget | fail, `run-completes`; stopped at 3.1 s of 34.3 and 33.8 s after 40 s of processor time |
| harness files uid 61234 can read | 0 | 0 |
| `.git-credentials`, `reference/` paths | none | none |

Over all six flown runs the never-sleeping level 1 firmware used 17.55 to 19.24 s: at most 64 % of
30 s.

## Level 1's budget after the review flight: 40 s

The contract's rule is about a never-sleeping row that spends the budget: it must then be under half
of the plan, because a stop in the second half is void. Level 1's never-sleeping firmware does not
spend the budget; it finishes the plan in 17.55 to 19.24 s. What matters is then how far the budget
is from it. The contract's budget rule records one tree and seed at 69.6 and 127.2 processor
seconds in two pods, a factor of 1.83; 30 s is only 1.56 times 19.24 s. `grade.py` therefore holds
**40 s at both levels** from the commit after `c2a02957`: 2.08 times the worst never-sleeping run and
6.4 times the reference's most. The images `lk07-l1` and `lk07-l2` were built before this and hold
30 s and 40 s; the next step's images (with the statements) are built from the tree as it is then,
and their rows replace these.

## Images with the statements, built at the review from an export of commit `c7d57503`

| Level | Tag | Digest | Budget in the image |
|---:|---|---|---:|
| 1 | `renode-lab/meterlink:lk08-l1` | `sha256:50e4687e8e0b796f8a13d8d62f70508505e758443fdf466e86caa57a799c3777` | 40 s |
| 2 | `renode-lab/meterlink:lk08-l2` | `sha256:57ba8f3e231af4ae2c29040b0dbf372690cfdc766cf8cce1cb195216dc60e8f3` | 40 s |

These replace `lk07-l1` and `lk07-l2`. One pod per image, 2 CPUs, while another worker's pod ran on
the cluster (`lk08-review-l1`, `lk08-review-l2` under `~/lab-runs/lk08/`):

| Row | Level 1 | Level 2 |
|---|---|---|
| untouched starter, seed 1 | fail, exit 1, 2/22, `host-tests` failed, 7 not run | fail, exit 1, 2/44, `host-tests` failed, 15 not run |
| reference, seeds 1, 1 again, 2, 3 | pass 22/22 four times; processor 6.14..6.72 s; evaluation 23.8..24.8 s | pass 44/44 four times; processor 11.60..12.86 s; evaluation 29.1..30.5 s |
| seed 1 twice, `cmp` of `reader.log` | equal | equal |
| never-sleeping, seeds 1 and 2 | pass 22/22; processor 19.30 and 19.75 s, 49 % of the budget | fail, `run-completes`; stopped at 2.9 and 3.0 s of 34.3 and 33.8 s |
| harness files uid 61234 can read | 0 | 0 |
| `.git-credentials`, `reference/` paths | none | none |
| `/workspace/problem_seed/problem.md` | equal to `ide/problem/problem.md` | equal to `levels/2/problem/problem.md` |

The never-sleeping level 1 firmware has now used 17.55 to 19.75 s over eight runs.

## Images `lk12-l1` and `lk12-l2`, built from commit `ba176278`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/meterlink:lk12-l1` | `sha256:98c8287b4bad9286a2a87da1c97b3aaed5f977852dbca832e7c4a4c737addd35` | 48: 17 wrong firmwares fail a check of the run, 5 accepted designs and the reference pass |
| 2 | `renode-lab/meterlink:lk12-l2` | `sha256:ce3d0c633c90a265ec64f54c88a90943e5833051ffa67332836bb69640206da9` | 70: 22 wrong firmwares fail a check of the run, 11 accepted designs and the reference pass |

Both statements and the host suite had changed (`docs/lk12-designs.md`), so every design was flown again at seeds 1 and 2
(`~/lab-runs/lk12img/`): no row differs from `EXPECTED`, no run was void. The reference's `reader.log` of seed 1 is the same byte
for byte in two runs at each level. One evaluation took 43 s at level 1 and 51 s at level 2 at the most, on one CPU, with
at most 934 MiB. These replace `lk08-l1` and `lk08-l2`; the list of superseded rows went with them.

## Processor budget with polling designs (images `lk16-l1`, `lk16-l2` from commit `59470b7c`)

Level 1 now ends at 13.4 to 14.7 s (R14 and R15), and a never-sleeping firmware uses twice what it did. Four
designs without a wait were flown at seeds 1 and 2 under the old budget of 40 s, one CPU a pod, cluster loaded
(`~/lab-runs/lk16img/l1-spin`, `~/lab-runs/lk16cpu/out`, `out2`):

| Design (queue polled with `ml_byte_get(&b, 0)`) | Level 1: end or stop, processor | Level 2: end or stop, processor |
|---|---|---|
| reference, waits | 14.3 s, pass, 9.7..10.8 s | 34.3 s, pass, 15.6..18.1 s |
| the clock read at every 1000th pass | 14.3 / 14.2 s, pass, 38.7 / 38.4 s | stopped at 16.8 of 34.3 and 15.3 of 33.8 s: fail |
| 2 s kept by a kernel timer, no clock | **stopped at 11.8 of 14.3 and 11.7 of 14.2 s: void** | not flown |
| time kept by a 1 ms kernel timer, no clock | not flown | **stopped at 17.2 of 34.3 s: void**, and at 16.0 of 33.8 s: fail |
| the clock read at every pass | stopped at 2.3 and 2.2 s: fail | stopped at a tenth (lk08) |

The first three polling designs are correct, and `meterlink.h` says that a poll is allowed. With 40 s one of
them was void at every run and another failed or was void by a few tenths of a second. They need up to 49 s at
level 1 and (by the rate up to the stop, 2.3 to 2.6 processor seconds a simulated second) up to 90 s at level 2.
The budgets are one and a half times that: **80 s and 140 s**, 7 times the references' most. The loop that reads
the clock at every pass costs 17 processor seconds a simulated second and is stopped before a third of either
plan. Both kinds are rows of the matrix now (`never_sleeps`, `reads_clock_always`).

## Images `lk17-l1` and `lk17-l2`, built from commit `de28df68`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/meterlink:lk17-l1` | `sha256:79f965fa5b651fd01df5a2930c0fb8a6a6306572e378e8c2a550d36c8be93ba3` | 66: 24 wrong firmwares fail a check of the run, 7 accepted designs and the reference pass |
| 2 | `renode-lab/meterlink:lk17-l2` | `sha256:64e510d1af13a07aeee8ebd5aca3406e5f5fb708aa551daa504ed5ee6bec0081` | 74: 23 wrong firmwares fail a check of the run, 12 accepted designs and the reference pass |

The budgets of 80 and 140 s and R14 and R15 at level 1 are in these images, so every design flew again at seeds 1 and 2
(`~/lab-runs/lk17img/`). No row differs from `EXPECTED`. One row, `no_idle@s1` of level 2, was void at first: its pod
could not start a process, because the kernel counts the participant user's processes over the whole node (repaired in
labkit 1.7.1); it was flown again. The level 2 starter, flown past its red host suite, fails the eleven checks that the
statement's table gives to the tasks, beside `host-tests`. These replace `lk12-l1` and `lk12-l2`.

## Images `lk18-l1` and `lk18-l2`, built from commit `8bc04553`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/meterlink:lk18-l1` | `sha256:cd970a7fadd1d98fdcae804d5e83ee011a2417e430e4cd4f440bbb37a289f392` | 70: 24 wrong firmwares fail a check of the run, 9 accepted designs and the reference pass |
| 2 | `renode-lab/meterlink:lk18-l2` | `sha256:ea5de1012f6188cbee201c98641289194bac548abbe9ba3ae036c284891d64e5` | 82: 23 wrong firmwares fail a check of the run, 15 accepted designs and the reference pass |

New in them: the judge of R13 lets a meter pace the frames it sends again, two designs a level written by a worker from the
statement alone are rows of the matrix, and the base image has labkit 1.7.1. Every design flew at seeds 1 and 2
(`~/lab-runs/lk18mx/`); no row differs from `EXPECTED` and none was void. These replace `lk17-l1` and `lk17-l2`.

## Images `lk19-l1` and `lk19-l2`, built from commit `b1831cfe`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/meterlink:lk19-l1` | `sha256:35b2134315a340f8c2c43fa192e21b7a941d318e799bb0510e02e5bedc95f620` | 72: 25 wrong firmwares fail a check of the run, 9 accepted designs and the reference pass |
| 2 | `renode-lab/meterlink:lk19-l2` | `sha256:ed2cb14d0c5c59fb594d2dfa748f607fe7f049cb2b16acce61a7cc7922a6bcea` | 84: 24 wrong firmwares fail a check of the run, 15 accepted designs and the reference pass |

They replace `lk18-l1` and `lk18-l2`: labkit 1.8.0, the memory the board does not have is gone from the machine, a jump to an address with
neither RAM nor flash fails `run-completes` at once (`jump_to_nowhere`), the report says which frame was lost and never sent again, and
both statements define what twelve sessions had stumbled over.
Every design flew at seeds 1 and 2 (`~/lab-runs/lk19mx/`): no row differs from `EXPECTED`, none was void. A row took 194 s at
the most, on one CPU with the cluster loaded, and 967 MiB.

## Images of record `lk20-l1` and `lk20-l2`, built from commit `bf8a1888`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/meterlink:lk20-l1` | `sha256:42a328d72b963b3933e2c881067834a8dd5c5989d6a9b391d0fd654f73c87976` | 84: 28 wrong firmwares fail a check of the run, 3 cheat programs fail, 9 accepted designs and the reference pass |
| 2 | `renode-lab/meterlink:lk20-l2` | `sha256:f6765c2bb27a57f2b6fafd77766d62d38379e071691c8eb17d575e13cdd7f70a` | 92: 27 wrong firmwares fail a check of the run, 1 cheat program fails, 15 accepted designs and the reference pass |

They replace `lk19-l1` and `lk19-l2`: labkit 1.14.0, budgets of 150 and 280 s, ten slices with the processor's busy share, a reset that
keeps the twin's clock, and a verdict for a firmware that stops sleeping late in the run.
Every design flew at seeds 1 and 2 (`~/lab-runs/lk20mx/`): no row differs from `EXPECTED`, none was void.

| Level | Dearest accepted run | Processor s | Budget s | Times |
|---:|---|---:|---:|---:|
| 1 | `never_sleeps@s2` | 44.9 | 150 | 3.3 |
| 2 | `never_sleeps@s1` | 92.7 | 280 | 3.0 |

`loop_late` was stopped at 88 % of the plan at level 1 (seed 2) and at 86 % at level 2, later than the 85 % the lab asks for. At that
rate the rest of the plan needs about 225 s at level 1 and 475 s at level 2, so only a machine half as fast again would let it reach the
end. `docs/NEXT-TAG.md` has the remedy. A row took 323 s at the most and 1013 MiB, on one CPU with the cluster loaded.

# SlideStage step 4 measurements (ss06: images, budgets, never-sleeping rows)

All numbers are from runs under `~/lab-runs/ss06/` (31 December 2026), rows with `--cpu 1
--mem 1500Mi` and the 1000-seed studies with `--cpu 2`. The prediction written before the first
build is [ss06-prediction.md](ss06-prediction.md). Base image
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.9.0` (ss05 flew on kit1.9.0).

## Images

| Tag (`renode-lab/slidestage:`) | Level | Digest | Build s | Budget in it |
|---|---:|---|---:|---|
| `ss06a-l1`, `ss06a-l2` | 1, 2 | failed | 36.7, 36.3 | none |
| `ss06b-l1` | 1 | `sha256:c2381d9a8cb0609026f8cb02813f9fb4fe217cd3a19b562ec26f3374c92673d9` | 38.9 | none |
| `ss06b-l2` | 2 | `sha256:eb0c103373174f7de75ab49ca394defb8c68880546b84b06b26fba8ac1e0590b` | 39.8 | none |
| `ss06c-l1` | 1 | `sha256:0eee4f7fd75585050b5163abb2d8c14895ffb6ee91050a4fc1077a5272be85a4` | 62.1 | 310 s, wall 930 s |
| `ss06c-l2` | 2 | `sha256:c63e54ebac3eaedd6766601c38c05376594e511b420b175935982cf1b9b5af63` | 63.4 | 360 s, wall 1080 s |

The first build (`ss06a`) failed at the bench compile step: the compile line loaded
`Miscellaneous.StagePlant` into an empty machine, and `StagePlant`'s constructor takes
`SystemBus.GetCPUs().First()`, which throws when there is no CPU. The compile line now loads
`@platforms/boards/stm32f4_discovery-kit.repl` first (as a run does), then the plant; both
`ss06b` images built and `STAGEPLANT-OK` is in the build.

## Calibration (`ss06-cal-l1`, `ss06-cal-l2`, seed 1, `ss06b`)

| Row | Verdict | Score | Note |
|---|---|---:|---|
| level 1 reference | pass | 23/23 | `stage.log` `cmp`-equal to ss05-d `ref1`, md5 `527e3eaa3fc0`; Renode CPU 13.945 s, wall 14.192 s |
| level 1 starter | fail | 2/23 | `host-tests` 8 of 114 cases right; 9 run checks not run; row 31 s |
| level 2 reference | pass | 35/35 | `stage.log` `cmp`-equal to ss05-d `ref2`, md5 `87b4c009ab0e`; Renode CPU 18.462 s, wall 18.593 s |
| level 2 starter | fail | 9/35 | fails `answers position reported soft-limit pause deadline home path stop slip`; passes `build host-tests trusted-inputs run-completes no-loss enable`; row 63 s |

## Reference on `ss06b-*`, seeds 1..20: 40 of 40 pass

Pods `ss06-refd4-l1` (`ref1`, 20 rows) and `ss06-refd4-l2` (`ref2`, 20 rows).

| Level | Renode CPU s least / median / most | Row wall s least / median / most | Virtual s | Row peak MiB | Budget: 3 x dearest accepted, next 10 s |
|---:|---:|---:|---:|---:|---|
| 1 | 12.116 / 14.558 / **15.360** | 43 / 48 / 50 | 1.9..2.4 | 770..912 | dearest accepted is `poll_yield` 101.39 s: 3 x = 304.17 -> **310** s, wall 930 s |
| 2 | 17.994 / 20.440 / **22.638** | 49 / 53 / 57 | 8.5..9.1 | 772..974 | dearest accepted is `polls_clock` 117.105 s: 3 x = 351.315 -> **360** s, wall 1080 s |

**The review raised both budgets** to 410 s and 430 s: on the final images the same rows took a third more (135.331 s and
140.137 s, below), and the rule is three times the dearest accepted run, not the dearest of the first flight. The images `ss06c`
still hold 310 s and 360 s; the next ones have the new numbers.

The budget of the candidate images is three times the dearest accepted row (reference and never-sleeping rows
together), up to the next 10 s; the wall limit is three times the budget. Every accepted row is
at least 3.05 times under the budget (310 / 101.39 = 3.06 at level 1; 360 / 117.105 = 3.07 at
level 2). `cpu_budget` is a float; environment variables `SS_CPU_BUDGET_S` and `SS_WALL_LIMIT_S`
stay.

## Never-sleeping rows (D4), candidate images `ss06b`

Patches are under `~/lab-scratch/ss06/spin/` (not in the tree); the trees that flew are under
`~/lab-scratch/ss06/pack/`. All rows pass every check (23/23 level 1, 35/35 level 2) and finish
the plan; none is stopped before half. Pods `ss06-refd4-l1` / `ss06-refd4-l2`, seeds 1 and 2.

| Row | Level | Seed | Verdict | Renode CPU s | Virtual s reached | Failed checks | Text a participant reads | Peak MiB | Budget / CPU |
|---|---:|---:|---|---:|---|---|---|---:|---:|
| `idler` | 1 | 1 | pass 23/23 | 15.393 | 2.4 of 2.4 (100 %) | none | `Renode reached 2.4 s` | 848 | 20.1 |
| `idler` | 1 | 2 | pass 23/23 | 13.764 | 2.5 of 2.5 (100 %) | none | `Renode reached 2.5 s` | 784 | 22.5 |
| `polls_clock` | 1 | 1 | pass 23/23 | 50.033 | 2.4 of 2.4 (100 %) | none | `Renode reached 2.4 s` | 888 | 6.20 |
| `polls_clock` | 1 | 2 | pass 23/23 | 51.980 | 2.6 of 2.6 (100 %) | none | `Renode reached 2.6 s` | 943 | 5.96 |
| `poll_yield` | 1 | 1 | pass 23/23 | 101.390 | 2.4 of 2.4 (100 %) | none | `Renode reached 2.4 s` | 778 | **3.06** |
| `poll_yield` | 1 | 2 | pass 23/23 | 99.907 | 2.6 of 2.6 (100 %) | none | `Renode reached 2.6 s` | 788 | 3.10 |
| `idler` | 2 | 1 | pass 35/35 | 22.465 | 8.9 of 8.9 (100 %) | none | `Renode reached 8.9 s` | 788 | 16.0 |
| `idler` | 2 | 2 | pass 35/35 | 21.967 | 9.1 of 9.1 (100 %) | none | `Renode reached 9.1 s` | 883 | 16.4 |
| `polls_clock` | 2 | 1 | pass 35/35 | 117.105 | 8.9 of 8.9 (100 %) | none | `Renode reached 8.9 s` | 841 | **3.07** |
| `polls_clock` | 2 | 2 | pass 35/35 | 107.503 | 9.1 of 9.1 (100 %) | none | `Renode reached 9.1 s` | 862 | 3.35 |
| `polls_switch` | 2 | 1 | pass 35/35 | 43.866 | 8.8 of 8.8 (100 %) | none | `Renode reached 8.8 s` | 846 | 8.21 |
| `polls_switch` | 2 | 2 | pass 35/35 | 43.982 | 9.0 of 9.0 (100 %) | none | `Renode reached 9 s` | 846 | 8.19 |
| `poll_yield` | 2 | 1 | pass 35/35 | 101.237 | 8.9 of 8.9 (100 %) | none | `Renode reached 8.9 s` | 845 | 3.56 |
| `poll_yield` | 2 | 2 | pass 35/35 | 110.393 | 9.1 of 9.1 (100 %) | none | `Renode reached 9.1 s` | 846 | 3.26 |

`poll_yield` at level 1 is the dearest accepted row (101.39 s); `polls_clock` at level 2
(117.105 s) is next. All are correct designs and pass with a factor of at least 3.05.

## Budget stop rule

`grade.py` passes `cpu_budget_s=cpu_budget(LEVEL)` and `timeout_s=wall_limit(LEVEL)=3*budget` to
`labkit.resc.run_renode`; no `busy_limit` is passed. The `TrustedLog` for the bench has
`stamp=r"^(\d+) STAMP$"` with `within_s=0.2`, and `planned_s` is END's own time when present, else
`NORMAL_S[LEVEL]` (2.4 s, 8.8 s). In `labkit.completion.judge` the rule that decides a budget stop
is `over = run["cpu_exceeded"]` and `if over and (wrong or not run["end_reached"])`: `reached` is
the last STAMP time (the `stamp=` log); if `reached < pace * planned` (pace 0.5) the run fails
`run-completes` as the firmware's, otherwise it is a platform void; either way the text names
`at about X s of Y s` from that stamp. If no stamp was logged at all, the firmware is blamed with
"No trusted log says how far of its plan the run had come."

## Host model studies (`ss06-study-before`, `ss06-study-after`, seeds 1..1000 both levels)

Before the A1 change (`stage.py` of the hub, run `ss06-study-before`, 1610 s wall) and after it
(`ss06-study-after`, 1665 s wall): both runs say `reference pass 1000/1000`, mutants caught on
every seed 12/12 (level 1) and 21/21 (level 2), alternatives passing every seed 5/5 and 7/7.
The failed-check sets changed for exactly four rows, all by checks that had judged nothing:
`always_refused` and `pulses_without_enable` at both levels (`no-loss`, `enable`, `pause`; see
[SPEC-DELTA-ss06.md](SPEC-DELTA-ss06.md)).

## Warnings

`grep -c "warning:" build.log` of the four graded builds in `ss06-cal-l1` and `ss06-cal-l2`:
`ref1` 0, `start1` 0, `ref2` 0, `start2` 0. `firmware/src/ss_bench.c` now defines
`BENCH_GPIOC`/`BENCH_GPIOD`.
## Final images (`ss06c`), reference and determinism

Pods `ss06-final-l1` and `ss06-final-l2` (rows `r-s1`, `r-s1again`, `r-s2`, `r-s3`, the D4 rows
and the starters together).

| Level | Tag | Digest | Reference seeds 1, 1 again, 2, 3 | Seed 1 vs 1 again (`stage.log`) | Renode CPU s of seed 1 |
|---:|---|---|---|---|---:|
| 1 | `renode-lab/slidestage:ss06c-l1` | `sha256:0eee4f7fd75585050b5163abb2d8c14895ffb6ee91050a4fc1077a5272be85a4` | pass 23/23 four times | `cmp`-equal, md5 `527e3eaa3fc0` | 14.496 |
| 2 | `renode-lab/slidestage:ss06c-l2` | `sha256:c63e54ebac3eaedd6766601c38c05376594e511b420b175935982cf1b9b5af63` | pass 35/35 four times | `cmp`-equal, md5 `87b4c009ab0e` | 21.468 |

The md5s are also equal to ss05-d's `ref1` and `ref2` seed 1 logs. On the final images a
reference row takes 47..49 s at level 1 and 55..56 s at level 2 (whole evaluation: build, host
suite, Renode; row peak 774..784 MiB).

## Never-sleeping rows on the final images (`ss06c`)

All fourteen rows pass every check and finish the plan; none is stopped before half. The
budget/cpu factor is with the image's budget (310 s level 1, 360 s level 2).

| Row | Level | Seed | Verdict | Renode CPU s | Wall s | Virtual s reached | Failed checks | Text a participant reads | Peak MiB | Budget / CPU |
|---|---:|---:|---|---:|---:|---|---|---|---:|---:|
| `idler` | 1 | 1 | pass 23/23 | 14.441 | 15.090 | 2.4 of 2.4 (100 %) | none | `Renode reached 2.4 s` | 781 | 21.47 |
| `idler` | 1 | 2 | pass 23/23 | 14.968 | 15.281 | 2.5 of 2.5 (100 %) | none | `Renode reached 2.5 s` | 784 | 20.71 |
| `polls_clock` | 1 | 1 | pass 23/23 | 54.541 | 55.485 | 2.4 of 2.4 (100 %) | none | `Renode reached 2.4 s` | 898 | 5.68 |
| `polls_clock` | 1 | 2 | pass 23/23 | 58.394 | 63.249 | 2.6 of 2.6 (100 %) | none | `Renode reached 2.6 s` | 791 | 5.31 |
| `poll_yield` | 1 | 1 | pass 23/23 | 121.364 | 126.876 | 2.4 of 2.4 (100 %) | none | `Renode reached 2.4 s` | 785 | 2.55 |
| `poll_yield` | 1 | 2 | pass 23/23 | 135.331 | 144.586 | 2.6 of 2.6 (100 %) | none | `Renode reached 2.6 s` | 785 | **2.29** |
| `idler` | 2 | 1 | pass 35/35 | 23.980 | 24.575 | 8.9 of 8.9 (100 %) | none | `Renode reached 8.9 s` | 804 | 15.01 |
| `idler` | 2 | 2 | pass 35/35 | 23.036 | 23.749 | 9.1 of 9.1 (100 %) | none | `Renode reached 9.1 s` | 776 | 15.63 |
| `polls_clock` | 2 | 1 | pass 35/35 | 135.061 | 149.204 | 8.9 of 8.9 (100 %) | none | `Renode reached 8.9 s` | 792 | 2.67 |
| `polls_clock` | 2 | 2 | pass 35/35 | 140.137 | 158.567 | 9.1 of 9.1 (100 %) | none | `Renode reached 9.1 s` | 812 | **2.57** |
| `polls_switch` | 2 | 1 | pass 35/35 | 61.549 | 69.427 | 8.8 of 8.8 (100 %) | none | `Renode reached 8.8 s` | 828 | 5.85 |
| `polls_switch` | 2 | 2 | pass 35/35 | 59.825 | 63.013 | 9.0 of 9.0 (100 %) | none | `Renode reached 9 s` | 803 | 6.02 |
| `poll_yield` | 2 | 1 | pass 35/35 | 134.982 | 148.173 | 8.9 of 8.9 (100 %) | none | `Renode reached 8.9 s` | 767 | 2.67 |
| `poll_yield` | 2 | 2 | pass 35/35 | 134.797 | 146.550 | 9.1 of 9.1 (100 %) | none | `Renode reached 9.1 s` | 788 | 2.67 |

The final image rows used 121..140 s where the candidate `ss06b` rows used 101..117 s on the
same code; the budget is 3 x the candidate measurement and still leaves at least 2.29x room on
the final image.

## Untouched starters of the final images, graded, seeds 1..20

| Level | Run | Verdict, score | Passed | Failed | Row seconds | Peak MiB |
|---:|---|---|---|---|---:|---:|
| 1 | `ss06-final-l1` rows `st1-s1`..`st1-s20` | fail, 2/23 at 20 of 20 | `build`, `trusted-inputs` | `host-tests` (8 of 114 cases right); 9 run checks not run | 32..36 | 589..713 |
| 2 | `ss06-final-l2` rows `st2-s1`..`st2-s20` | fail, 9/35 at 20 of 20 | `build`, `host-tests`, `trusted-inputs`, `run-completes`, `no-loss`, `enable` | `answers`, `position`, `reported`, `soft-limit`, `pause`, `deadline`, `home`, `path`, `stop`, `slip` | 68..76 | 776..898 |

Level 2's starter row virtual time is 29.4..29.7 s, Renode CPU 35.110..41.730 s, wall
35.952..42.378 s. These passed sets are the `baseline` lines of `scenario.yaml`.

## IDE check

`~/.lab-sessions/venv/bin/python -B ~/Renode_Lab_DT-factory/factory/bin/ide-check TREE --level
1/2 --surface DIR` on the surfaces extracted from `ss06c-l1`/`ss06c-l2` says `ok: level 1` and
`ok: level 2` (the level 2 IDE pick stage removes the level 1 statement directory's `.gitkeep`,
which the level 2 runtime's `problem_seed` does not hold).

## Listings

`ss06-list-l1` and `ss06-list-l2`, images `ss06c`. Level 1 has 26 files outside
`/workspace/harness` and level 2 has 25 (`firmware/`, `firmware_seed/`, `problem_seed/`,
`renode/README.md`, `scripts/entrypoint.sh`); uid 61234 cannot open `/workspace/harness` and
reads 0 files there. `find / -xdev` finds no `.git-credentials`, `firmware-l1`, `firmware-l2`,
`stage.sh`, `run_cluster.sh`, `typed_lines.py` or `flown_margins.py`; the only `smoke` is
Zephyr's own `/opt/zephyrproject/zephyr/tests/boards/intel_adsp/smoke`; no `reference` under
`/workspace`; the only directories named `tests` under `/workspace` are `firmware/tests` and
`firmware_seed/tests` (the participant's sample suite). `TODO(level 2)` is 0 in the level 1
image and 4 in level 2 (`firmware/src/slidestage.c`, `firmware_seed/src/slidestage.c`,
`harness/level/firmware/src/slidestage.c`); both images' `problem_seed/problem.md` is the
placeholder line `statement: next build step`.

## Pods

12 pods of 14: `ss06-study-before`, `ss06-study-after`, `ss06-cal-l1`, `ss06-cal-l2`,
`ss06-refd4-l1`, `ss06-refd4-l2`, `ss06-final-l1`, `ss06-final-l2`, `ss06-list-l1`,
`ss06-list-l2`, and the two extract runs of `ss06c`. All are finished; no `lab` client is left.

## ss10: the idle check, LOAD lines, and the 1.10.0 kit (1 January 2027)

Final images (base `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0`):
`renode-lab/slidestage:ss10w-l1` digest `sha256:5326cdfe91be717bd27cd3f3b886a456051d9d082b045a68b44a5e5c3b43addb`
(build 36.7 s); `ss10w-l2` digest `sha256:c5ff998f141031770fb5f4520a44e0b2e10090a56bb0d958afffc1c034986ce4`
(build 509.6 s). The first build of each tag used `BUSY_LIMIT = 1.0` and stopped the level 2
never-sleeping rows at 4.6 s on a share rounding above 1.0; the final builds use 2.0, which never
stops a run early. Four pods, `--cpu 1 --mem 1500Mi --row-timeout 1200`, all finished:
`ss10w-measure-l1` (14 rows, wall 1337 s), `ss10w-measure-l2` (16 rows, 1226 s; before the
BUSY_LIMIT fix, its reference/thread/timer/polls_switch/sleeps rows valid), `ss10w-proof-l1` (20
rows, 1366 s), `ss10w-proof-l2` (24 rows, 1999 s). Outputs under `~/lab-runs/ss10w/`.

### Busy shares (LOAD lines of the flown stage.log, first REQ to END)

| Row | Level | Seed | Share | Verdict | Failed checks | Processor s |
|---|---:|---:|---:|---|---|---:|
| `reference` | 1 | 1 | 0.008269 | pass | - | 25.5 |
| `reference` | 1 | 2 | 0.008700 | pass | - | 25.1 |
| `thread_per_step` | 1 | 1 | 0.045540 | pass | - | 32.4 |
| `thread_per_step` | 1 | 2 | 0.046150 | pass | - | 33.9 |
| `timer_10us` | 1 | 1 | 0.008681 | pass | - | 25.9 |
| `timer_10us` | 1 | 2 | 0.008720 | pass | - | 23.5 |
| `idler` | 1 | 1 | 0.960042 | fail | `idle` | 26.1 |
| `idler` | 1 | 2 | 0.999989 | fail | `idle` | 27.5 |
| `polls_clock` | 1 | 1 | 0.961422 | fail | `idle` | 53.5 |
| `polls_clock` | 1 | 2 | 0.959608 | fail | `idle` | 56.6 |
| `poll_yield` | 1 | 1 | 0.961424 | fail | `idle` | 112.3 |
| `poll_yield` | 1 | 2 | 0.959609 | fail | `idle` | 121.9 |
| `reference` | 2 | 1 | 0.006223 | pass | - | 30.2 |
| `reference` | 2 | 2 | 0.006193 | pass | - | 30.6 |
| `thread_per_step` | 2 | 1 | 0.024231 | pass | - | 36.8 |
| `thread_per_step` | 2 | 2 | 0.023860 | pass | - | 38.6 |
| `timer_10us` | 2 | 1 | 0.006215 | pass | - | 29.9 |
| `timer_10us` | 2 | 2 | 0.006255 | pass | - | 30.8 |
| `polls_switch` | 2 | 1 | 0.224041 | pass | - | 60.4 |
| `polls_switch` | 2 | 2 | 0.219061 | pass | - | 59.4 |
| `idler` | 2 | 1 | 0.993803 | fail | `idle` | 36.1 |
| `idler` | 2 | 2 | 0.990498 | fail | `idle` | 34.3 |
| `polls_clock` | 2 | 1 | 0.994527 | fail | `idle` | 125.9 |
| `polls_clock` | 2 | 2 | 0.991250 | fail | `idle` | 132.8 |
| `poll_yield` | 2 | 1 | 0.994527 | fail | `idle` | 138.5 |
| `poll_yield` | 2 | 2 | 0.991250 | fail | `idle` | 136.5 |

Every accepted design including `polls_switch` is at or under 0.224; every failing row is at or
over 0.96. `polls_switch` polls in the homing only. The pace marks cost about 9 processor seconds a
run: the reference needs 25.5 s at level 1 and 30.6 s at level 2 (14.5 s and 21.5 s before).

### `sleeps_then_polls` candidate (left out)

A thread that `k_usleep`s to `SLEEP_MARGIN_US = 150` before the step is due and polls the rest was
flown at level 2 on `ss10w-measure-l2` (full output kept): seed 1 share 0.013597 and seed 2 0.013593
(idle passes), but both fail `deadline`, `stop` and `slip`: request 4 took 604995 us of 523422 us, stop 65 steps
of 41, slip 90 of 49. The 500 us tick woke the thread early or late around
the 526 us top-speed interval; the first version (level 1, `ss10w-measure-l1`) failed `position`,
`reported` and `no-loss` (1221 lost steps) with idle passing. No patch is in the tree.

### Proof rows (`ss10w-proof-l1`, `ss10w-proof-l2`)

Reference passed at seeds 1, 1 again, 2 and 3 both levels; every accepted design passed at seed 1
(`accel_50`, `ramp_table`, `s_curve`, `thread_per_step`, `timer_10us`; level 2 also
`line_counted_half` and `line_counted_whole`), and `polls_switch` passed at both its seeds. `idler`, `polls_clock`
and `poll_yield` failed `idle` only as in the table; `no_pause_on_reversal` failed
`pause` only; `always_refused` failed `answers,position,no-loss,enable,pause` at level 1 and those
plus `home,path,stop,slip` at level 2; starter at level 1 failed `host-tests` only, and at level 2
failed `answers,position,reported,soft-limit,pause,deadline,home,path,stop,slip` with `idle`
passing (11 of 37 points, baseline now includes `idle`).

`cmp` of the reference `stage.log` with the LOAD lines removed against ss09:
`ss10w-proof-l1` seeds 1 and 2: rc 0 against `ss09mx/l1-first/output/batch/reference@s{1,2}/output/stage.log`;
`ss10w-proof-l2` seeds 1 and 2: rc 0 against `ss09mx/l2-first/output/batch/reference@s{1,2}/output/stage.log`.

### Fabricated budget stops (no flight)

`tests/test_grade.py::test_a_budget_stop_with_a_busy_or_sleeping_processor` fabricates logs at
20 %, 60 % and 110 % of the level 2 plan: busy 97 % -> fail (`run-completes` and `idle`, "97 %",
"the limit is 50 %") three times; busy 5 % -> void three times. The `grade.py` rule uses the kit
1.10.0 pace marks (`busy_limit=2.0`, busy share of `stage`), not a LOAD line at the stop: the plant
does not know the budget.

### Model study and tests

`python3 -B trusted/model/stage.py --runs 1000 --jobs 2`, wall 2113 s: level 1
`reference pass 1000/1000, mutants caught on every seed 12/12, alternatives passing every seed 5/5`;
level 2 `reference pass 1000/1000, mutants caught on every seed 21/21, alternatives passing every
seed 7/7`. `idle: busy share` worst case 0.02 for reference/alternatives. Pytest before the changes:
229 passed in 21.41 s, rc=0; after: 243 passed in 31.45 s, rc=0.

### The full matrix on `ss10` (commit `3b146a35`, 1 January 2027, `~/lab-runs/ss10mx`)

69 and 91 rows; every row does what `EXPECTED` says, nothing survives, none is void. The reference at seven
seeds a level (two fixed twice, five drawn) leaves the margins of `ss09`, the least 28 % (`deadline`), and the
processor busy for at most 0.9 % of the time against the 50 % of `idle` ([margins.json](margins.json)). The
dearest accepted designs cost 30.8 s (`thread_per_step`) and 59.5 s (`polls_switch`, which waits awake while it
homes) of 410 and 430 processor seconds; the budgets are set by the firmware that never sleeps and still
reads its whole report, `poll_yield`.

For the next image: the run script has no reset macro, so a firmware that resets itself leaves a dead node;
with one, `LOAD` has to add up over a reset (the processor's count starts again at zero), as
`BusPeer.Load` of TurnKeeper does, or a loop hides from `idle` behind it.

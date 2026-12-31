# PartiSafe step 4 measurements (pb06: images, budgets, never-sleeping rows)

All numbers are from runs under `~/lab-runs/pb06/` (pods and packs under `~/lab-scratch/pb06/`).
The prediction written before the first build is `docs/pb06-prediction.md`. The candidate images
were `renode-lab/partisafe:pb06a-l1` / `pb06a-l2`; the budget images `pb06b-l1` / `pb06b-l2` were
built with the first budget (30 s / 60 s), and `pb06c-l1` / `pb06c-l2` with the moved budget
(40 s / 140 s; see "Moved budget" below). Base image
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.1`.

## Images

| Level | Tag | Digest | Build seconds | From |
|---:|---|---|---:|---|
| 1 | `renode-lab/partisafe:pb06a-l1` | `sha256:5880e43427c88a60170f453f1f006fc46f9be9ac473d7956cc2ebca7fccbaa2a` | 74.5 | `export-a` (141 files, `export-a.sha256`), 01:16:21-01:17:35 |
| 2 | `renode-lab/partisafe:pb06a-l2` | `sha256:e3ef13e527a5d34a80f838300a8eb8a8913dc5df1a20e6cec28e29cc128d82a2` | 73.1 | same export |
| 1 | `renode-lab/partisafe:pb06b-l1` | `sha256:18521a6cead01418773daf8d244f07783a82d3448d4286630e7ae68762fd209e` | 73.5 | `export-b` (grade.py budgets 30 / 60) |
| 2 | `renode-lab/partisafe:pb06b-l2` | `sha256:ca0f92c27643f6e3bc25a105baa2cede926e351ca2769216ec660f352be43f4d` | 74.7 | same export |
| 1 | `renode-lab/partisafe:pb06c-l1` | `sha256:e661ecfe9a9a9f151e3fcd36b0584e5a4435b132df318343c7fef1cc638b487e` | 74 | `export-c` (grade.py budgets 40 / 140) |
| 2 | `renode-lab/partisafe:pb06c-l2` | `sha256:3c4ddb0aeadbc11bea8d65b76322b086b2b63054379cfdf64864c02033d383b3` | 74 | same export |

Every build compiles `harness/renode/PartiBench.cs` once (`PARTIBENCH-OK`).

## Calibration (before any other row)

| Row | Pod | Exit | Verdict | Detail |
|---|---|---:|---|---|
| level 1 reference, level 1, seed 1 | `pb06-cal2-l1` `cal-l1-ref` | 0 | pass, 25/25, 12/12 checks | Renode CPU 9.609 s, wall 12.674 s; row 52 s; `bench.log` `cmp`-equal to pb05 `ref1_s1`, md5 `37146d4e4797` |
| untouched level 1 starter, seed 1 | same pod | 1 | fail, 2/25 | `host-tests` failed, 9 run checks not run; row 40 s |
| level 2 reference, level 2, seed 1 | `pb06-cal2-l2` `cal-l2-ref` | 0 | pass, 39/39, 17/17 checks | Renode CPU 17.968 s, wall 29.336 s; row 72 s; `bench.log` `cmp`-equal to pb05 `ref2_s1`, md5 `93a1e22d398f` |
| untouched level 2 starter, seed 1 | same pod | 1 | fail, 2/39 | `host-tests` failed, 15 run checks not run; row 38 s |

## Reference on `pb06a-*`, seeds 1 to 20 (20 of 20 pass each level)

| Level | Pod | Renode processor seconds min / median / max | Renode wall min / median / max | Whole evaluation wall min / median / max | Virtual s | Row peak MiB | Pod peak MiB |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | `pb06-ref-l1` | 7.269 / 8.299 / **8.868** (seed 1) | 11.354 / 11.965 / 12.272 | 47 / 49 / 51 s | 6.1..6.5 | 778..895 | 936.8 |
| 2 | `pb06-ref-l2` | 14.615 / 16.064 / **18.051** (seed 3) | 28.247 / 28.965 / 29.490 | 65 / 68 / 70 s | 22.6..23.5 | 767..916 | 960.0 |

Budget arithmetic (D3: three times the most `cpu_seconds`, rounded up to the next 10 s):

| Level | Most (s) | 3x (s) | First `CPU_BUDGET_S` | Ratio budget / most |
|---:|---:|---:|---:|---:|
| 1 | 8.868 | 26.604 | **30** | 3.383 |
| 2 | 18.051 | 54.153 | **60** | 3.324 |

## Reference on `pb06b-l1`, seeds 1, 1 again, 2, 3, and the pair

Pod `pb06-all-l1` (`--mem 3Gi`, 30 rows, wall 1329.52 s, pod peak 906.8 MiB): `r-l1-s1`,
`r-l1-s1-again`, `r-l1-s2`, `r-l1-s3` all pass 25/25 (exit 0); Renode processor 8.917, 8.549,
8.980, 8.501 s. `cmp` of seed 1 and seed 1 again: **equal** (`PAIR_L1_CMP_EQ`), md5
`37146d4e4797`, also equal to pb05 `ref1_s1`.

Level 2, pod `pb06d-min` (31 December 02:47 to 02:57, `--mem 1500Mi`, 7 rows, pod peak 1043 MiB) on `pb06d-l2`, the
image of commit `518eb1ac`: the same four rows pass 39/39; Renode processor 17.921, 17.811, 17.141 and 17.730 s. `cmp`
of seed 1 and seed 1 again: **equal**, md5 `93a1e22d398f`, also equal to pb05 `ref2_s1`.

## Untouched starter of the images, graded, seeds 1 to 20

Pod `pb06-all-l1` rows `starter-l1-s1..s20`: all 20 fail, exit 1, 2/25, passed `build`,
`trusted-inputs`, failed `host-tests`, 9 run checks not run; 36-39 s a row; peak 655..754 MiB.
Level 2, pod `pb06d-start` on `pb06d-l2` (`--mem 1240Mi`), rows `starter-l2-s1..s20`: all 20 fail, exit 1, 2/39, passed
`build`, `trusted-inputs`, failed `host-tests`, 15 run checks not run; 37-40 s a row; peak 663..754 MiB.
`scenario.yaml` declares `baseline: [build, trusted-inputs]` for both levels.

## Never-sleeping rows (D4), level 1 on `pb06b-l1`

Patched supervisors are under `~/lab-scratch/pb06/pack/spin-*/` (not in the tree). Rows under
`--mem 3Gi`, seeds 1 and 2.

| Row | Seed | Verdict | Renode CPU s | Virtual s reached | Factor 1.5 rule / stop | Failed checks | Text a participant reads |
|---|---:|---|---:|---|---|---|---|
| `spin-mailbox-l1` | 1 | **pass** 25/25 | 19.386 | 6.3 of 6.3 (100 %) | correct; 30 / 19.386 = 1.548 | none | `run-completes`: "Renode reached 6.3 s" |
| `spin-mailbox-l1` | 2 | **pass** 25/25 | 19.891 | 6.2 of 6.2 (100 %) | correct; 30 / 19.891 = 1.508 | none | "Renode reached 6.2 s" |
| `spin-clock-l1` | 1 | **pass** 25/25 | 20.024 | 6.3 of 6.3 (100 %) | correct; 30 / 20.024 = **1.498** (under 1.5) | none | "Renode reached 6.3 s" |
| `spin-clock-l1` | 2 | **pass** 25/25 | 19.878 | 6.2 of 6.2 (100 %) | correct; 30 / 19.878 = 1.509 | none | "Renode reached 6.2 s" |
| `spin-plugin-l1` | 1 | **fail** 4/25 | 23.302 | 6.3 of 6.3 (100 %) | wrong design (plugin starved); 30 / 23.302 = 1.287 | `unprivileged honest wall-write wall-read report held restart heartbeat` | `unprivileged`: "job 1: the plugin was not run"; `honest`: "job 1 never answered" |
| `spin-plugin-l1` | 2 | **fail** 4/25 | 21.821 | 6.2 of 6.2 (100 %) | wrong design; 30 / 21.821 = 1.375 | same 8 | same |

Peak memory 785..788 MiB a row. The mailbox and clock rows are correct designs that finished the
plan; the clock row at seed 1 had only 1.498x room under the 30 s budget, so the budget moved once
to 40 s at level 1 (factor 40 / 20.024 = 1.998; mailbox 40 / 19.891 = 2.011; plugin-spin
40 / 23.302 = 1.716). The plugin row is not a correct design: the reference supervisor sits above
the plugin, so a supervisor spinning on `done` with `K_NO_WAIT` starves the plugin; the judge
fails `honest` (and the seven checks that need the plugin to run), as expected. It is not stopped
before half of the plan at any budget of 30 s or more because its whole-plan CPU use is 21.8..23.3 s;
with the moved budgets it has 1.5x room or more.

`pb06-all-l1` rows `spin-*` took 59..62 s each (build and host suite included).

## Moved budget (level 2 arithmetic)

The budget was chosen from level 1 before level 2's rows had flown: the level 1
poller needed about 3.18 processor seconds per virtual second (20.024 s for 6.3 s). At level 2 a
plan of 22.6..23.2 virtual s therefore needs about 72..74 s of processor time, more than the
60 s budget, so a 60 s budget would stop the poller in the second half of the plan (void). The
budget moves once to **140 s** (140 / 74 = 1.89x; even the tighter plugin-spin loop at
3.70 s per virtual s, 23.2 x 3.70 = 86 s, gives 140 / 86 = 1.63x), with wall limit 3 x 140 = 420 s
(level 1: 40 s, wall limit 120 s). The environment variables stay as they are.

Measured since, pod `pb06d-min` on `pb06d-l2`, seed 1, all three to the end of the plan (22.6 of 22.6 s):

| Row | Verdict | Renode CPU s | Budget / CPU | Failed checks |
|---|---|---:|---:|---|
| `spin-mailbox-l2` | **pass** 39/39 | 63.462 | 2.21 | none |
| `spin-clock-l2` | **pass** 39/39 | 63.334 | 2.21 | none |
| `spin-plugin-l2` | **fail** 4/39 | 73.016 | 1.92 | the plugin starves: 14 checks, `honest` and `unprivileged` first |

2.80 processor seconds a virtual second, less than level 1's 3.18, so the estimate above was on the safe side. At the
first budget of 60 s both correct designs would have ended void.

## Listings inside the final images

`pb06-listings-l1` (image `pb06b-l1`, `--mem 100Mi`): the participant surface has 28 files outside
`harness/` (29 with the listing itself): 12 in `firmware/` (including `tests/`), 12 in
`firmware_seed/`, 2 in `problem_seed/` (`.gitkeep`, `problem.md` = `statement: next build step`),
`renode/README.md`, `scripts/entrypoint.sh`; `LEVEL=1`. uid 61234 can read **0** files under
`/workspace/harness` (`ls: cannot open directory '/workspace/harness': Permission denied`); root
sees 19 harness files (given 8, level `LEVEL`, model 2, native 2, renode 1, tools 5: `checks.py`,
`gen_plan.py`, `gen_resc.py`, `grade.py`, `judge.py`; the four excluded tools are absent). No
`.git-credentials`, `firmware-l1`, `firmware-l2` under `/workspace`, no `*reference*` path under
`/workspace`; `find / -name smoke` finds only the base Zephyr tree's unrelated
`/opt/zephyrproject/zephyr/tests/boards/intel_adsp/smoke` (no `trusted/smoke` in the image). Level 1
starter heads `/* Yours: ... */`, 0 `TODO(level 2)` lines.

`pb06-listings-l2` (image `pb06b-l2`, `--mem 100Mi`): 27 files outside `harness/` (28 with the
listing): 12 in `firmware/`, 12 in `firmware_seed/`, `problem_seed/problem.md` =
`statement: next build step`, `renode/README.md`, `scripts/entrypoint.sh`; `LEVEL=2`; 0 harness
files readable by uid 61234 (root sees 21: the level 1 `given/` plus `level/firmware/src/{ps_pure.c,
supervisor.c}` and `level/LEVEL`); no `.git-credentials`, `firmware-l1`, `firmware-l2` or
`*reference*` under `/workspace`; `find / -name smoke` only the base Zephyr tree's unrelated path;
`TODO(level 2)` lines in `ps_pure.c` 2 and `supervisor.c` 4.


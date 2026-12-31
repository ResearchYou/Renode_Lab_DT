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


# PartiSafe pt02 (labkit 1.9.0): busy limit, budgets, spin and poll rows

Base `...-kit1.9.0`. Images built from this tree (dirty, revision `5ef1c6a4`):
`renode-lab/partisafe:k19-pt02-l1` (`sha256:9530ec22897361507fa3cbaaa84bcef904b523962fc400e468e124ca845d883a`),
`renode-lab/partisafe:k19-pt02-l2` (`sha256:333d94db3b67b65a46d11a663fcf5e410e07f48a1539afb823bf0637af119991`), then
rebuilt after the reference share in the statements was corrected from 2 % to 0.5 % from the proof's
own marks: `renode-lab/partisafe:k19-pt02-l1` `sha256:dc7da64cfb935db6cf81dc403069a9bbbc50aeb86b71d894a2ed20adfc110338`,
`renode-lab/partisafe:k19-pt02-l2` `sha256:fd816507a0a1cdf7c64a0ebde12734934f92a95ab34a06d756897eb2e86322e4` (only the two
statement files differ, the grader is the same). The proof pods below flew on the first digests. `python3 -c "import labkit; print(labkit.__version__)"` in the
image prints `1.9.0`.

## Before the limit and the budget: pt02-m1, pt02-m2

Pods on `pt01-l1`/`pt01-l2` (the image of record's code; kit 1.8.0), seeds 1..4, `PS_RUN_ANYWAY=1`:
processor seconds (`run.renode_cpu_seconds`).

| Level | Pod | Reference, 4 seeds | poll_sleep (`k_usleep(100)`), 4 seeds | Dearest accepted | 3x, next 10 s | Budget | Wall |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | `pt02-m1` | 9.910..10.391 | 11.041..12.317 | 12.317 | 40 | 40 s | 120 s |
| 2 | `pt02-m2` | 18.868..19.184 | 22.285..25.140 | 25.140 | 80 | 80 s | 240 s |

All 16 rows passed. Budget/most ratio: 3.247 at level 1 and 3.182 at level 2; the wall limit is
three times the budget.

## Limit and proof: pt02-p1, pt02-p2

One pod a level on the proof images, `--cpu 1 --mem 1400Mi`, `--full-output`; shares are
`run.renode_busy.n0` at the last mark, in percent; limit 60 % (`BUSY_LIMIT = 0.6`, 130 times the
highest reference). `cpu` and `wall` are Renode's seconds (`run.renode_cpu_seconds`,
`run.renode_wall_seconds`); `row s` is the pod table's seconds per row.

| Level | Row | Max share | cpu s | wall s | row s | Verdict / failed |
|---:|---|---:|---:|---:|---:|---|
| 1 | reference s1..s4 | 0.4528..0.4536 % | 8.690..9.598 | 12.268..12.890 | 50..54 | pass |
| 1 | starter s1 | - | - | - | 38 | fail `host-tests`; passed `build`, `trusted-inputs` |
| 1 | jump_to_nowhere s1 | 1.1343 % | 7.982 | 12.191 | 49 | fail `run-completes` (Renode 154), 0x60000000 at 5.0 of 6.3 s |
| 1 | spin s1 | 97.936 % | 8.523 | 8.569 | 45 | fail `run-completes`, Renode 155, stopped at 1.3 of 6.3 s |
| 1 | poll_yield s1 | 100 % (first mark 0.63 s) | 40.045 | 40.571 | 78 | fail `run-completes`, Renode 152, budget at 1.0 of 6.3 s |
| 1 | poll_sleep s1..s4 | 1.4760..1.4768 % | 9.833..10.070 | 12.074..12.189 | 49..50 | pass |
| 1 | restart_after_100ms s1..s4 | 0.4522..0.4537 % | 7.694..9.431 | 11.663..12.780 | 48..51 | pass |
| 2 | reference s1..s4 | 0.4360..0.4374 % | 14.288..16.952 | 28.570..29.609 | 66..72 | pass |
| 2 | starter s1 | - | - | - | 37 | fail `host-tests`; passed `build`, `trusted-inputs` |
| 2 | jump_to_nowhere s1 | 1.1015 % | 7.901 | 12.407 | 49 | fail `run-completes` (Renode 154), 0x60000000 at 5.0 of 22.6 s |
| 2 | spin s1 | 94.450 % | 10.626 | 10.876 | 47 | fail `run-completes`, Renode 155, stopped at 2.3 of 22.6 s |
| 2 | poll_yield s1 | no mark | 80.047 | 84.730 | 120 | fail `run-completes`, Renode 152, budget at 2.1 of 22.6 s |
| 2 | poll_sleep s1..s4 | 1.4183..1.4240 % | 20.681..21.596 | 28.937..29.431 | 67..70 | pass |
| 2 | deadline_100ms s1..s4 | 0.4360..0.4374 % | 15.270..15.949 | 28.493..29.295 | 66..68 | pass |
| 2 | back_off_200ms s1 | 0.4375 % | 15.729 | 29.151 | 69 | pass |

`spin` was stopped at the first mark at or after 1.0 s (`at=1.2602 s` at level 1, `2.2601 s` at
level 2): `ps_job_wait(&job, K_NO_WAIT)` polls the mailbox between jobs while the supervisor still
sleeps on `done` during a job, hence 94 to 98 % and not 100 %. `poll_yield` at level 1 reaches the
first mark (0.6301 s, before `busy_after_s = 1.0`) with share 1.0 and its budget stop at 40 s finds
1.0 of 6.3 virtual seconds, below half; at level 2 it reaches no mark and the stop at 80 s finds no
share, 2.1 of 22.6 s by the bench's last `STAMP`, so `completion.judge` fails `run-completes`
through its half rule. `grade.py` has no budget rule of its own: it calls `labkit.completion.judge`.

## Untouched logs of the reference: byte comparison

At seeds 1 and 2, both levels, `bench.log`, `plan.txt` and `console.log` from `pt02-p1`/`pt02-p2`
are byte for byte those of the image of record `pt01` (`pt01mx/l1-first`, `l2-first`,
`reference@s1`, `reference@s2`): 24,579 / 24,225 / 90,607 / 92,900 bytes of `bench.log`, 577 / 1,861
bytes of `plan.txt`, 1,600 / 4,075 bytes of `console.log`. Only `renode.log` differs (temporary
path, the mark lines, the end marker's random word).

## The matrix of pt02

`~/lab-runs/pt02mx`, images `partisafe:pt02-l1`/`-l2` from commit d69b9464, 31 December: 172 rows, no mismatch
against `trusted/mutations/EXPECTED` (level 1: 23 mutants, 7 attacks, 9 accepted designs; level 2: 27, 7 and 13).
The least margin of the reference is 31.9 % (heartbeat gap); `docs/margins.json` has all of them.

## Level 2 plugin v2 table: pt03 (31 December)

Images built from the tree at `4da3bf6a` (dirty) with `--build-arg LEVEL=1`/`2`:
`renode-lab/partisafe:k19-pt03-l1` digest `sha256:533b91a1d7180c3de3d74c5a4137748a5bdc56413e65eba38e2b8f4f1fb3db53`
(build 35.1 s) and `k19-pt03-l2` digest
`sha256:feaed93269b07b8c750e48d2291a70f32c0ddc58522fd7c794c2181cfff5c2d2` (build 384.7 s).
Pods `pt03-l1` (2 rows, wall 106.71 s, peak 897.5 MiB) and `pt03-l2` (21 rows, `--cpu 1
--mem 1400Mi`, wall 1404.57 s, peak 1030.2 MiB), each row under `--row-timeout 900`.

Level 1: reference seeds 1 and 2 pass 25/25; `bench.log`, `plan.txt` and `console.log` are byte
for byte those of `~/lab-runs/pt02mx/l1-first` (24579/577/1600 and 24225/577/1600 bytes).
Level 2: reference seeds 1..4 and `clears_all_before_every_run` seeds 1 and 2 pass 39/39;
`starter@s1` fails `host-tests`; `scratch_never_cleared`, `scratch_cleared_after_memory_fault_only`
and `clears_the_box_only` fail only `honest` at both seeds. The eight carry firmwares of
`~/lab-runs/carry/partisafe-pt02-l2` at seed 1: the six that passed before fail only `honest`;
`ana-georgescu-r01` stops at `host-tests` as before; `ioana-popescu-r01` fails its old ten checks
(including `honest`).

Model 3,000 seeds: reference and `always` pass 3,000/3,000; the three wrong clearing policies fail
`honest` alone at 3,000/3,000 seeds, with wrong-command error 20..200 after clamping (doc
`docs/pt03-prediction.md`). R1 `answer after the plugin's own time` on the twin: reference worst
8968 us (margin 0.641; slowest honest job 160..519 us, margin 0.979..0.994), `always` worst
9016 us at the slowest job (margin 0.639); model 8370 us (margin 0.665).

## The matrix of pt05 (night to 1 January 2027)

`~/lab-runs/pt05mx`, images `partisafe:pt05-l1` (`sha256:533b91a1d718...`, the bytes of `k19-pt03-l1`) and
`pt05-l2` (`sha256:060aac99eb87...`) from commit 34595e02: 182 rows, no void, no mismatch against
`trusted/mutations/EXPECTED` (level 1: 23 mutants, 7 attacks, 9 accepted designs; level 2: 31, 7 and 14). Level 1's
`bench.log` and `plan.txt` at seeds 1 and 2 are byte for byte those of `pt02`. The least margin of the reference is
31.9 % (heartbeat gap), at level 2 33.5 % for `held` (valve after the answer, 9.97 of 15 ms). Processor seconds: the
reference at most 7.5 and 14.5, `poll_sleep` 10.1 and 19.7 of 40 and 80.

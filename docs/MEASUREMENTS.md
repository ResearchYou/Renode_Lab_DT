# MedPanel step 4 measurements (mp08: images, budgets, never-sleeping rows)

All numbers are from runs under `~/lab-runs/mp08/` (pods and packs under `~/lab-scratch/mp08/`).
The candidate images were `renode-lab/medpanel:mp08c-l1` / `mp08c-l2`; the images after the
budgets were set are `renode-lab/medpanel:mp08d-l1` / `mp08d-l2`. Base image
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.0`. The prediction written before
the first build is `docs/mp08-prediction.md`; where it was wrong is in `docs/SPEC-DELTA-mp08.md`.
Step 1 (mp04) measurements are in the git history of this file; the step 3 numbers are in
`docs/REFERENCE.md` and `docs/SPEC-DELTA-mp07.md`.

## Images

| Level | Tag | Digest | Build seconds | Unpacked root (`du -sb /`, excl. /proc /sys /dev /run) | `/workspace` bytes | From |
|---:|---|---|---:|---:|---:|---|
| 1 | `renode-lab/medpanel:mp08c-l1` | `sha256:32983b274db94c01ab7577f457913a07ae2c3c255dcd2e97c398346913a452df` | 52.9 | not measured | not measured | `export-mp08c`, 11:27:32–11:28:26 |
| 2 | `renode-lab/medpanel:mp08c-l2` | `sha256:badce9bdb355eac8a976b6fb49539917f6b08125c9078b4e0a03eb7b85aa1264` | 53.9 | not measured | not measured | `export-mp08c`, 11:27:32–11:28:26 |
| 1 | `renode-lab/medpanel:mp08d-l1` | `sha256:2b1db4b3b6ac183413884b0a20c66e32989a4be3fcaf50ccb50aa9bc45998036` | 113.6 | 9,396,004,520 (8.75 GiB) | 176,569 | `export-mp08d`, `mp08-size-l1` |
| 2 | `renode-lab/medpanel:mp08d-l2` | `sha256:3c8a93fae1d150785670d75370e2e107580bb90271663c20ca56638575a37e36` | 112.9 | 9,396,019,935 (8.75 GiB) | 191,984 | `export-mp08d`, `mp08-size-l2` |

Both builds compile `harness/renode/PanelPlant.cs` once in the build (`PANELPLANT-OK`); the
two `mp08d` builds were slower than `mp08c` because they ran while pods were flying. Export
listings: `~/lab-scratch/mp08/export-mp08c.sha256` (132 files) and `export-mp08d.sha256`; neither
contains `.git-credentials`.

## Calibration (before any other row)

| Row | Pod | Exit | Verdict | Detail |
|---|---|---:|---|---|
| level 1 reference, level 1, seed 1 | `mp08-cal-l1` `cal-l1-ref` | 0 | pass, 17/17, 9/9 checks | none; Renode CPU 11.194 s, wall 11.475 s; row 42 s |
| untouched level 1 starter, seed 1 | `mp08-cal-l1` `cal-l1-starter` | 1 | fail, 2/17, 2/9 checks | `host-tests` failed; 6 run checks not run; row 30 s |
| level 2 reference, level 2, seed 1 | `mp08-cal-l2` `cal-l2-ref` | 0 | pass, 36/36, 17/17 checks | none; Renode CPU 11.297 s, wall 11.462 s; row 42 s |

`cmp` of `cal-l1-ref`'s `panel.log` against `mp07-p4l1` `output/output/l1s1/panel.log`: equal,
md5 `d838c54bf5ee0614bce938611e409da8` (starts `d838c54bf5ee` as the brief's known answer).

## Reference on candidate `mp08c-*`, seeds 1 to 20 (20 of 20 pass each level)

| Level | Pod | Renode processor seconds min / median / max | Renode wall min / median / max | Whole evaluation wall min / median / max | Virtual s | Row peak memory | Pod peak memory |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | `mp08-ref-l1` | 10.366 / 10.766 / 13.679 (seed 20) | 10.447 / 10.876 / 13.878 | 40 / 41 / 48 s | 20.7 | 942 MiB | 1062.4 MiB |
| 2 | `mp08-ref-l2` | 10.359 / 10.7675 / 13.711 (seed 15) | 10.473 / 10.951 / 13.881 | 40 / 42 / 48 s | 20.7 | 953 MiB | 955.4 MiB |

Budget arithmetic (D6: three times the most `cpu_seconds`, rounded up to the next 10 s):

| Level | Most (s) | 3x (s) | `CPU_BUDGET_S` | Ratio budget / most |
|---:|---:|---:|---:|---:|
| 1 | 13.679 | 41.037 | **50** | 3.655 |
| 2 | 13.711 | 41.133 | **50** | 3.647 |

The images `mp08c-*` and `mp08d-*` were flown with this 50 s budget and a wall limit of 120 s.
**The budget is now 80 s and the wall limit 240 s** (`trusted/tools/grade.py`): the never-sleeping
rows below show correct firmware that needs 48.7 s at level 1 and was stopped at 95 % of the plan at
level 2, which is no fault the statement could name. 80 s is 5.8x the reference's most and 1.5x
what that firmware needs at level 2 (50.1 s for 19.7 s of plan, so about 53 s for 20.7 s). The wall
limit is 3x the budget, so that a throttled pod does not end a run by the clock first.

## Reference on the final images `mp08d-*`, seeds 1, 1 again, 2, 3, and the pair

`mp08-final-l1` rows `d-l1-s1`, `d-l1-s1-again`, `d-l1-s2`, `d-l1-s3` all pass 17/17 (exit 0);
Renode processor 10.605, 10.569, 11.387, 10.620 s; Renode wall 10.759, 10.754, 11.772, 10.864 s;
rows 40–41 s; pod peak 890.8 MiB. `mp08-final-l2` rows `d-l2-s1`, `d-l2-s1-again`, `d-l2-s2`,
`d-l2-s3` all pass 36/36 (exit 0); Renode processor 10.563, 10.590, 11.330, 10.781 s; Renode wall
10.756, 10.752, 11.667, 10.964 s; rows 40–41 s; pod peak 892.2 MiB.

Pair checks: `PAIR_L1_CMP_EQ` (md5 `d838c54bf5ee0614bce938611e409da8`) and `PAIR_L2_CMP_EQ`
(md5 `1ed97e2ec1a80a5554a2b7e172220fb5`), equal byte for byte. Seed 1 on each final image also
`cmp`-equals mp07's `mp07-p4l1` `l1s1` and `mp07-p4l2` `l2s1` `panel.log`.

## Untouched starter of the image, graded, seeds 1 to 20 per level

| Level | Pod rows | Result on every seed | Score | Passed | Failed | Not run |
|---:|---|---|---|---|---|---:|
| 1 | `mp08-final-l1` `starter-l1-s1..s20` | fail, exit 1 | 2/17 | `build`, `trusted-inputs` | `host-tests` | 6 |
| 2 | `mp08-starter-l2` `starter-l2-s1..s20` | fail, exit 1 | 14/36 | `build`, `host-tests`, `trusted-inputs`, `run-completes`, `encoder`, `step`, `status`, `priority` | the nine `onset hysteresis spike latch ack silence resound buzzer lamp` | 0 |

Level 1 starter rows took 28–30 s each; level 2 starter rows 38–42 s each (median 40 s).
`scenario.yaml` declares the baselines measured above:

```yaml
baseline:
  1: [build, trusted-inputs]
  2: [build, host-tests, trusted-inputs, run-completes, encoder, step, status, priority]
```

## Level 2 starter with `MP_RUN_ANYWAY=1`, seeds 1 to 20 (all 20 judged fail, 14/36)

Pod `mp08-anyway-l2` rows `anyway-l2-s1..s20`, 36–41 s each (median 38.5 s), passes of 20:

| Check | Passes | Check | Passes |
|---|---:|---|---:|
| build | 20 | ack | 0 |
| host-tests | 20 | silence | 0 |
| trusted-inputs | 20 | resound | 0 |
| run-completes | 20 | buzzer | 0 |
| encoder | 20 | lamp | 0 |
| step | 20 | onset | 0 |
| status | 20 | hysteresis | 0 |
| priority | 20 | spike | 0 |
| latch | 0 | | |

## Never-sleeping firmware (D7), reference with its `mp_sleep_us` call removed

Patched files are `~/lab-scratch/mp08/pack/spin-l1/src/medpanel.c` and `spin-l2/src/medpanel.c`
(not in the tree). Rows under `--mem 3Gi`. D7 expected stopped, verdict fail through
`run-completes`; measured:

| Level | Seed | Pod / row | Where stopped | Verdict | Reason text | Renode wall / row wall | Pod peak memory |
|---:|---:|---|---|---|---|---|---:|
| 1 | 1 | `mp08-spin-l1` `spin-l1-s1` | not stopped; reached 20.7 s of 20.7 s | **pass**, 17/17, exit 0; Renode CPU 48.706 s under the 50 s budget | `run-completes`: "Renode reached 20.7 s" | 49.455 s / 78 s | 897.7 MiB |
| 1 | 2 | `mp08-spin-l1` `spin-l1-s2` | not stopped; reached 20.7 s of 20.7 s | **pass**, 17/17, exit 0; Renode CPU 48.722 s | `run-completes`: "Renode reached 20.7 s" | 49.136 s / 78 s | 897.7 MiB |
| 2 | 1 | `mp08-spin-l2` `spin-l2-s1` | about 19.7 s of 20.7 s (95 %) | **void**, exit 3, 3/3 points recorded (build, host-tests, trusted-inputs), `run-completes` not judged | "the simulation was stopped at about 19.7 s of 20.7 s: with this firmware it used 50 s of processor time, the limit is 50 s. It had come 50% of its plan or further, so the grading machine was probably busy: run it again. If this happens every time, your firmware keeps the processor busy somewhere." (Renode CPU 50.051 s) | 50.464 s / 82 s | 878.9 MiB |
| 2 | 2 | `mp08-spin-l2` `spin-l2-s2` | about 19.7 s of 20.7 s (95 %) | **void**, exit 3 | same text, "19.7 s of 20.7 s", "50 s of processor time, the limit is 50 s" (Renode CPU 50.091 s) | 50.472 s / 80 s | 878.9 MiB |

So the never-sleeping firmware did not stop before half of the plan on either level: level 1
finished the whole plan in 48.706 / 48.722 s of the 50 s budget and passed; level 2 was stopped at
19.7 s of 20.7 s after 50.051 / 50.091 s and is void (pass of 3 points recorded, `run-completes`
not judged). For this the budget went from 50 to 80 s. Row peak memories were 786 / 767
MiB (level 1) and 762 / 766 MiB (level 2).

## The 80 s budget, measured (mp08r)

Images `renode-lab/medpanel:mp08r-l1` / `mp08r-l2`, built from `9af9bb2d` (`CPU_BUDGET_S` 80 s, wall
limit 240 s); rows under `~/lab-runs/mp08r/l1` and `l2`. "Clock" waits by reading `mp_now_us()`,
"inputs" waits by reading `mp_input_read()` until the next pass is due; both never sleep.

| Firmware | Level | Seeds | Verdict | Renode processor seconds | Reached |
|---|---:|---|---|---:|---:|
| reference | 1, 2 | 1, 1 again, 2 | pass; `panel.log` equal to mp08's | 9.2 to 10.0 | 20.7 s |
| reference, wait removed | 1 | 1, 2 | pass 17/17 | 49.304, 49.297 | 20.7 s |
| reference, wait removed | 2 | 1, 2 | pass 36/36 | 53.556, 52.142 | 20.7 s |
| clock | 1 | 1, 2 | fail, `run-completes` | stopped at 80 | 5.6, 5.6 s |
| clock | 2 | 1, 2 | fail, `run-completes` | stopped at 80 | 5.3, 5.4 s |
| inputs | 1 | 1, 2 | fail, `run-completes` | stopped at 80 | 5.3, 5.8 s |
| inputs | 2 | 1, 2 | fail, `run-completes` | stopped at 80 | 5.4, 5.4 s |

The budget is 5.8 times the reference's most (13.711 s) and 1.49 times the most a correct firmware
without any wait used (53.556 s). The polling loops stop at 26 to 28 % of the plan, well before the
half at which a stop is judged void, so they fail and say why.

## Listings inside the final images

`mp08-listings-l1` (`listings-l1.txt`): 27 files under `/workspace` outside `harness/` (the
listing itself included): 11 in `firmware/` (including `firmware/tests/`), 11 in `firmware_seed/`,
2 in `problem_seed/` (`.gitkeep`, `problem.md`), `renode/README.md`, `scripts/entrypoint.sh`, the
listing. `LEVEL=1`. uid 61234 can read 0 files under `/workspace/harness` (`ls: cannot open
directory '/workspace/harness': Permission denied`); root sees 24 harness files. No
`.git-credentials` anywhere, no `*reference*` path under `/workspace`; the given `mp_pure.h` has
the new D2 comment ("at exactly 30000 us it is" count 1). Starter heads: `Yours to write`.

`mp08-listings-l2` (`listings-l2.txt`): 26 files outside `harness/` (25 without the listing): 11
in `firmware/`, 11 in `firmware_seed/`, 1 in `problem_seed/` (`problem.md`), `renode/README.md`,
`scripts/entrypoint.sh`. `LEVEL=2`; 0 harness files readable by uid 61234 (root sees 26); no
`.git-credentials`; no `*reference*` path. Starter is the level 1 reference plus 5 `TODO(level 2)`
lines in `medpanel.c` (0 in `mp_pure.c`); `harness/level` holds `LEVEL` and
`firmware/src/{medpanel.c,mp_pure.c}`. Both `problem.md` files are `statement: next build step`.

## Tests

`TMPDIR=$HOME/lab-scratch/mp08/tmp`, `pt-wait.sh`, one process, `-p no:cacheprovider`, `python -B`:
**`586 passed in 33.63s`** (564 before; +10 in `tests/test_host_designs.py`, +8 in
`tests/test_image_layout.py`, +4 in `tests/test_scenario_yaml.py`). Pods used **14 of 14**.
`git status --short` is in the report. No `__pycache__`, `.pyc`, `.o` or compiled files in the
tree.

## Images `mp15-l1` and `mp15-l2`, built from commit `6ee17279`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/medpanel:mp15-l1` | `sha256:5948ca9ba866770c48e5ed5c0098205f4fa1ee7751e56cd9d95f28f830660379` | 64: 19 wrong firmwares fail a check of the run, 11 accepted designs and the reference pass |
| 2 | `renode-lab/medpanel:mp15-l2` | `sha256:a681d9dec84fca4a26448ef9e9dc9eede384ff0941ef6d45596ae44838153186` | 98: 35 wrong firmwares fail a check of the run, 12 accepted designs and the reference pass |

They replace `mp14-l1` and `mp14-l2` (commit `4943bb9f`): labkit 1.7.1, one sentence more in the level 2 statement (no run starts
an alarm during a silence), and at each level two designs written from the statement alone. The odd push press is certain in
every plan of these images, and the statement's silence and acknowledge sentences are judged.
Every design was flown at seeds 1 and 2 (`~/lab-runs/mp15mx/`): no row differs from `EXPECTED`, no run was void. The
reference's `panel.log` of seed 1 is the same byte for byte in two runs at each level. A row took 59 s at the most, on one
CPU with the cluster loaded, and 960 MiB. The level 2 starter, whose host suite is green, fails the nine checks that hint 1 names.

## Images `mp16-l1` and `mp16-l2`, built from commit `c5a4e9a7`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/medpanel:mp16-l1` | `sha256:0d2313fd778dc887beb5406c6194c6da8b3a4f240f52f0e22ecee362475ca850` | 66: 20 wrong firmwares fail a check of the run, 12 accepted designs and the reference pass |
| 2 | `renode-lab/medpanel:mp16-l2` | `sha256:858c716daf02e621bbe1ad4a9c5dc953cf47f68f6a83dbccab5885b051fec3f3` | 100: 36 wrong firmwares fail a check of the run, 13 accepted designs and the reference pass |

They replace `mp15-l1` and `mp15-l2`: labkit 1.8.0, the memory the board does not have is gone from the machine, a jump to an address with
neither RAM nor flash fails `run-completes` at once (`jump_to_nowhere`), and both statements say what twelve sessions had asked.
Every design flew at seeds 1 and 2 (`~/lab-runs/mp16mx/`): no row differs from `EXPECTED`, none was void. A row took 52 s at
the most, on one CPU with the cluster loaded, and 927 MiB.

## Images of record `mp18-l1` and `mp18-l2`, built from commit `8041ff6a`

| Level | Tag | Digest | Rows flown |
|---:|---|---|---|
| 1 | `renode-lab/medpanel:mp18-l1` | `sha256:62073e799505f4f9c7f37f732f40d2281ad641f4c46595b3edd708fcd87f9d8d` | 80: 24 wrong firmwares fail a check of the run, 12 accepted designs and the reference pass |
| 2 | `renode-lab/medpanel:mp18-l2` | `sha256:cbfc362adf1588d810785eddef12bd281571737ec20ad0999d38d29c3277c2f5` | 114: 40 wrong firmwares fail a check of the run, 13 accepted designs and the reference pass |

They replace `mp16-l1` and `mp16-l2`: labkit 1.14.0 with a busy limit of 60 %, a processor budget of 50 s instead of 80 s (the dearest
accepted design, `irq_edges`, takes 16.3 s), a loop that begins late (`loop_late`, `reset_loop_late`) fails instead of being void, and
four programs that claim a working panel without reading it (`claims_*`). Every design flew at seeds 1 and 2 (`~/lab-runs/mp18mx/`): no
row differs from `EXPECTED`, none was void. The reference's `panel.log` of seed 1 is byte for byte that of `mp16`, and the same in two
runs. The late rows start at 13.8 s and are stopped at 14.5 s, 70 % of the plan. A row took 92 s at the most, on one CPU with the
cluster loaded, and 975 MiB.

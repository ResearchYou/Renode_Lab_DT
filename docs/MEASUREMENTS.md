# CargoLog step 4 measurements (cl07: images, budgets, never-sleeping rows)

Runs under `~/lab-runs/cl07/` (31 December 2026), rows with `--cpu 1`. The prediction written before the
first build is [cl07-prediction.md](cl07-prediction.md). Base image
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.8.0` (cl01..cl06 flew on kit1.7.1).

## Images

| Tag (`renode-lab/cargolog:`) | Level | Digest | Build s | Budget in it |
|---|---:|---|---:|---|
| `cl07a-l1` | 1 | `sha256:3b640ebb8a0d80bf23f02f68afb5a4a39ccc3f3f1b29ffd29563eb2ad34c7b61` | 33.7 | none |
| `cl07a-l2` | 2 | `sha256:566c54ee5da944606cb81a46a29118242e763e15aa0f74bc714fcdc1d1adb86e` | 376.8 | none |
| `cl07b-l1` | 1 | `sha256:aa088ba8f2ba8c4b82aed3d91026b16ad61a9e0f3d750a531de39c9d85aa160e` | 33.7 | 70 s, wall 210 s |
| `cl07b-l2` | 2 | `sha256:2e5a581fe73da4a16171a6790a4bd97d4a0e2a4e5595a3bdaff0cebed3536cfd` | 395.2 | 160 s, wall 480 s |

## Calibration (`cl07-cal-l1`, `cl07-cal-l2`, seed 1, `cl07a`)

| Row | Verdict | Score | Note |
|---|---|---|---|
| level 1 reference | pass | 24/24 | `cargo.log` `cmp`-equal to cl06 `pod5` `ref1` |
| level 1 starter | fail | 2/24 | `host-tests` 36 of 229 cases right |
| level 2 reference | pass | 33/33 | `cargo.log` `cmp`-equal to cl06 `pod5` `ref2` |
| level 2 starter | fail | 28/33 | `answers`, `double` |

## Reference over seeds 1..20 (`cl07a`, runs `ref-l1`, `ref-l2a` 1..11, `ref-l2b` 12..20): 40 of 40 pass

| Level | Renode CPU s least / median / most | Renode wall s | Whole evaluation s | Row peak MiB | Budget: 3 x most, up to 10 s |
|---:|---:|---:|---:|---:|---|
| 1 | 17.1 / 18.6 / 22.5 | 17.5 / 18.8 / 22.8 | 48 / 51 / 61 | 830..865 | 67.6 -> **70** (3.11x), wall 210 |
| 2 | 39.4 / 43.3 / 52.6 | 40.0 / 44.6 / 53.5 | 71 / 78 / 90 | 814..917 | 157.8 -> **160** (3.04x), wall 480 |

## Final images (`cl07b`, runs `final-l1`, `final-l2`, `--mem 3Gi`)

Reference at seeds 1, 1 again, 2, 3 passes at both levels. `cargo.log` of seed 1 and seed 1 again is
`cmp`-equal: md5 `52bcae57843a52b152c8505b80667085` (level 1), `be7af91d51b38b6b2feb29ef1bb5ff06` (level 2).

## Never-sleeping rows (the reference's `wait_ready` changed, or a counting thread added)

All twelve pass every check (24/24, 33/33); none is stopped. Participant text of `run-completes`:
"Renode reached N s".

| Row | Level | Seed | Virtual s | Renode CPU s | Budget / CPU | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| status (no sleep) | 1 | 1 / 2 | 1.8 / 1.8 | 19.7 / 18.5 | 3.55 / 3.79 | 827 / 825 |
| spin (`k_busy_wait(50)`) | 1 | 1 / 2 | 1.8 / 1.8 | 20.7 / 20.7 | 3.37 / 3.39 | 823 / 831 |
| idler (lowest preemptible thread) | 1 | 1 / 2 | 1.8 / 1.8 | 19.2 / 17.6 | 3.65 / 3.97 | 824 / 826 |
| status | 2 | 1 / 2 | 5.7 / 5.7 | 49.8 / 46.4 | 3.21 / 3.45 | 880 / 895 |
| spin | 2 | 1 / 2 | 5.7 / 5.7 | 74.2 / 67.5 | **2.16** / 2.37 | 834 / 829 |
| idler | 2 | 1 / 2 | 6.0 / 6.0 | 38.7 / 39.0 | 4.14 / 4.10 | 827 / 828 |

The dearest accepted row of level 2 (spin, 74.2 s) has only 2.16 times its own time under the 160 s of
`cl07b-l2`. Polling without a sleep is a correct design here, so the budget of level 2 is three times that
row: 222.6 -> **230 s**, wall 690 s, from the next image on. Level 1 keeps 70 s (22.5 s is its dearest row).

## Untouched starters, graded, seeds 1..20

| Level | Run, image | Verdict, score | Passed | Failed | Row s |
|---:|---|---|---|---|---:|
| 1 | `cl07-st-l1`, `cl07a-l1` | fail, 2/24 at 20 of 20 | `build`, `trusted-inputs` | `host-tests` (33..37 of 229 cases right, the draws differ); 9 run checks not run | 29..32 |
| 2 | `cl07-st-l2`, `cl07b-l2` | fail, 28/33 at 20 of 20 | the other 14 | `answers`, `double` (Renode CPU 15.3 / 16.6 / 18.1 s) | 44..49 |

These are the `baseline` lines of [scenario.yaml](../scenario.yaml). Level 1's starter stops before Renode, so
the budget that `cl07a` lacks does not reach it.

## Listings (`cl07-list-l1`, `cl07-list-l2`, images `cl07b`)

Outside `harness/`: `firmware/`, `firmware_seed/`, `problem_seed/`, `renode/README.md`,
`scripts/entrypoint.sh`. uid 61234 reads 0 files under `/workspace/harness`. `find / -xdev` finds no
`.git-credentials`, `firmware-l1`, `firmware-l2` or staff-only tool; the only `smoke` is Zephyr's own
`tests/boards/intel_adsp/smoke`. No `reference` path under `/workspace`. Level 1's image has no
`TODO(level 2)`; level 2 has three lines in `cl_ftl.c` (seed, firmware and `harness/level`).

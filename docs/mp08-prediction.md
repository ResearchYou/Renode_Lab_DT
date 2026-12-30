# mp08 prediction (MedPanel images, budgets, never-sleeping rows), written before the first image build

Written before either candidate image `renode-lab/medpanel:mp08c-l1` / `mp08c-l2` was built or any
pod of this task flew; not edited afterwards. mp08 is the first half of build step 4 of SPEC
section 8: the two images, `scenario.yaml`, the processor budget and the measurements against
them. No statement, hint or `docs/SCENARIO.md` in this task.

Known before the images: the baseline image `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.0`
and `trusted/tools/grade.py` on it gave the level 1 reference seed 1 (mp07 `podA` `p1-s1`) Renode
processor 10.696 s and wall 9.846 s, the level 2 reference seed 1 (`p2-s1`) processor 10.872 s
and wall 10.661 s, on a 20.7 s plan. The level 2 starter failed the nine checks
`onset hysteresis spike latch ack silence resound buzzer lamp` on seeds 1..3 and on the host
model's 40 plans; the level 1 starter fails `host-tests` before any run check. The never-sleeping
probe of step 1 (`mp04-cost1`) spent 332.27 processor seconds for the whole 20.7 s plan.

## Budgets (D6) and whole-evaluation wall

| Level | Predicted reference processor max on image, seeds 1..20 | 3x | Rounded up to next 10 s | Predicted `CPU_BUDGET_S` | Predicted wall of one graded evaluation |
|---|---:|---:|---:|---:|---:|
| 1 | 10.9 s | 32.7 s | 40 | **40** | about 28 s |
| 2 | 11.1 s | 33.3 s | 40 | **40** | about 29 s |

The wall limit goes from 300 s to 120 s; no measured number is expected to forbid it (one
evaluation is predicted about 28..29 s, Renode wall about 10..11 s).

## Calibration (first image, before any other row)

| Row | Predicted exit | Predicted verdict | Predicted failed / not run |
|---|---:|---|---|
| `mp08c-l1`, level 1 reference, seed 1 | 0 | pass | none; 17/17 points, 9 of 9 checks |
| `mp08c-l1`, untouched level 1 starter, seed 1 | 1 | fail | `host-tests`; the 5 run checks are `not run` (build and trusted-inputs pass) |
| `mp08c-l2`, level 2 reference, seed 1 | 0 | pass | none; 36/36 points, 17 of 17 checks |

The level 1 reference `panel.log` at seed 1 is predicted `cmp`-equal to `mp07-p4l1`
`output/output/l1s1/panel.log` (md5 starts `d838c54bf5ee`): same plan, same firmware, same plant.

## Graded untouched starter, per level (D4)

| Level | Prediction |
|---|---|
| 1 | `fail`, exit 1, the same on every seed of 1 to 20: passes `build` and `trusted-inputs`, fails `host-tests`, all 5 run checks `not run`. 2/17 points, 2 of 9 checks. |
| 2 | `fail`, exit 1, the same on every seed of 1 to 20: passes `build`, `host-tests`, `trusted-inputs`, `run-completes`, `encoder`, `step`, `status`, `priority`; fails `onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer`, `lamp`. 14/36 points, 8 of 17 checks. |

Predicted `scenario.yaml` baseline:
```yaml
baseline:
  1: [build, trusted-inputs]
  2: [build, host-tests, trusted-inputs, run-completes, encoder, step, status, priority]
```

## Level 2 starter with `MP_RUN_ANYWAY=1`, passes over seeds 1 to 20 (of 20)

Predicted from mp07 P3 (seeds 1, 2, 3) and the host model's 40 level 2 plans:

| Check | Predicted passes | Check | Predicted passes |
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

## Never-sleeping rows (D7)

The level reference with its `mp_sleep_us` call removed (a patch in `~/lab-scratch/mp08/pack/`,
not in the tree), flown at seeds 1 and 2 per level under the 40 s budget:

| Level | Budget | Predicted stop | Predicted verdict / `run-completes` | Predicted wall | Predicted peak memory |
|---|---:|---|---|---:|---:|
| 1 | 40 s | about 2.3..2.7 virtual s of 20.7 s (about 12 %, well under half) | **fail** (exit 1): `run-completes` fails, "Firmware that never sleeps makes a simulation this slow"; other run checks not run | about 45..55 s | about 2.9 GiB |
| 2 | 40 s | about 2.3..2.7 virtual s of 20.7 s (about 12 %, well under half) | **fail** (exit 1): `run-completes` fails; other run checks not run | about 45..55 s | about 2.9 GiB |

The factor from the stop (about 2.5 s) to half the plan (10.35 s) is predicted over 4 (the brief
needs at least 1.5). If a row ends void or passes, that is reported with the numbers and nothing
is changed.

## Image layout and sizes

Both images are the base plus one layer: util-linux, procps, gcc and libc6-dev (if the base lacks
them), the harness (tools, model, native driver and suite, the PanelPlant model, the given
harness files), the chosen level's starter, its statement and `renode/README.md`; no `reference/`,
`tests/`, `docs/`, `trusted/smoke/`, other level's starter or `.git-credentials`. Predicted size
about 9.4 GB unpacked as MeterLink's kit1.7.0 images. The build compiles `PanelPlant.cs` once
(`PANELPLANT-OK`).

## Comparisons and repeats predicted

- `panel.log` at seeds 1 and 2 from each image is `cmp`-equal to mp07's `l1s1` / `l1s2` and `l2s1`
  / `l2s2` logs (same firmware, plant model and seed; the image only changes the paths).
- Two reference runs at seed 1 in one pod leave `panel.log` byte for byte equal.
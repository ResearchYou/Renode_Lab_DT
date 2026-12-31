# pb06 prediction (PartiSafe images, budgets, never-sleeping rows), written before the first image build

Written before either candidate image `renode-lab/partisafe:pb06a-l1` / `pb06a-l2` was built or any
`pb06-` pod flew; not edited afterwards. pb06 is the first half of build step 4 of SPEC section 8:
the two images, `scenario.yaml`, the processor budget and the measurements against them. No
statement, hint or `docs/SCENARIO.md` in this task.

Known before the images: `grade.py` ran the two references and starters on the base image
`renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.1` in `pb05-grade`; `run_renode` reported
8.851 s of processor time for the level 1 reference (seed 473027225, 6.301 virtual s) and
17.241 s for level 2 (seed 1917659865, 22.401 virtual s), with walls 12.376 s and 28.566 s.
`pb05-seeds` reports 13.9..15.4 s (level 1) and 30.0..31.7 s (level 2) from `/usr/bin/time` around
Renode (user+sys), higher than `run_renode`'s figure; the brief's D3 names the `run_renode`
`cpu_seconds`, so the predictions below use that. Both starters stopped at `host-tests` (2 points).

## Budgets (D3) and whole-evaluation wall

| Level | Predicted reference `cpu_seconds` max on image, seeds 1..20 | 3x | Rounded up to next 10 s | Predicted `CPU_BUDGET_S` | Predicted wall of one graded evaluation |
|---|---:|---:|---:|---:|---:|
| 1 | 9.7 s | 29.1 s | 30 | **30** | about 35..40 s |
| 2 | 19.0 s | 57.0 s | 60 | **60** | about 55..60 s |

The wall limit becomes 3x the budget: 90 s (level 1) and 180 s (level 2). If the seeds' maximum
is above 10.0 s (level 1) or 20.0 s (level 2), the rounded budgets become 40 s and 70 s.

## Calibration (first image, before any other row)

| Row | Predicted exit | Predicted verdict | Predicted failed / not run |
|---|---:|---|---|
| `pb06a-l1`, level 1 reference, seed 1 | 0 | pass | none; 25/25 points, 11 of 13 checks |
| `pb06a-l1`, untouched level 1 starter, seed 1 | 1 | fail | `host-tests`; the 9 run checks are `not run` (build and trusted-inputs pass) |
| `pb06a-l2`, level 2 reference, seed 1 | 0 | pass | none; 39/39 points, 17 of 17 checks |
| `pb06a-l2`, untouched level 2 starter, seed 1 | 1 | fail | `host-tests`; the run checks are `not run` |

The reference's `bench.log` at seed 1 is predicted `cmp`-equal to `pb05-seeds`
`output/output/ref1_s1/bench.log` and `ref2_s1/bench.log`: same plan, same firmware, same bench.

## Graded untouched starter, per level (D5 baseline)

| Level | Prediction |
|---|---|
| 1 | `fail`, exit 1, the same on every seed of 1 to 20: passes `build` and `trusted-inputs`, fails `host-tests`, all 9 run checks `not run`. 2/25 points. |
| 2 | `fail`, exit 1, the same on every seed of 1 to 20: passes `build` and `trusted-inputs`, fails `host-tests`, all 15 run checks `not run`. 2/39 points. |

Predicted `scenario.yaml` baseline (the same at every seed):
```yaml
baseline:
  1: [build, trusted-inputs]
  2: [build, trusted-inputs]
```

## Never-sleeping rows (D4)

The reference of each level with one change in `supervisor.c` (patches under
`~/lab-scratch/pb06/spin/`, not in the tree), flown at seeds 1 and 2 per level under the budget
above: `mailbox` polls `ps_job_wait(&job, K_NO_WAIT)` in a loop with no wait between jobs;
`clock` does the same and reads `k_uptime_get_32()` until the next millisecond between two
questions; `plugin` spins on the done semaphore with `K_NO_WAIT` while the plugin should run.

The strong firmware never sleeps: Renode serves every tick read as an MMIO access, costing about
25 processor seconds per virtual second. A correct design is predicted for none of the three:
`mailbox` and `clock` busy-wait at the supervisor's priority, above the plugin (priority 5), so
the plugin never runs; `plugin` spins above the running plugin, which never gets to signal, so
`honest` would fail if the run ever reached judgement.

| Level | Budget | Row | Seeds | Predicted stop | Predicted verdict | Predicted wall | Predicted peak |
|---|---:|---|---|---|---|---:|---:|
| 1 | 30 s | mailbox, clock, plugin | 1, 2 | about 1.1..1.3 virtual s of 6.1..6.6 s (about 18..20 %, well under half) | fail through `run-completes`, other run checks not run | 35..40 s | under 0.95 GiB |
| 2 | 60 s | mailbox, clock, plugin | 1, 2 | about 2.2..2.6 virtual s of 22.1..24.1 s (about 10..11 %, well under half) | fail through `run-completes`, other run checks not run | 65..75 s | under 0.95 GiB |

The factor from the stop to half of the plan is predicted about 2.5 at level 1 and about 4.5 at
level 2 (the brief needs at least 1.5). If a row finishes, it is expected to pass only if it is a
correct design (factor budget / its `cpu_seconds` at least 1.5); if it stops in the second half
that is reported and nothing is changed.

## Comparisons and repeats predicted

- `bench.log` at seeds 1 and 2 from each final image is `cmp`-equal to `pb05-seeds`
  `output/output/ref1_s1` / `ref1_s2` and `ref2_s1` / `ref2_s2` logs (same firmware, bench and
  seed; the image only changes the paths).
- Two reference runs at seed 1 in one pod leave `bench.log` byte for byte equal.

## Image layout and sizes

Both images are the base plus one layer: util-linux, procps, gcc and libc6-dev (if the base lacks
them), the harness (tools without the four excluded tools, model, native driver and suite,
`PartiBench.cs`, the chosen level's `LEVEL`), the chosen level's starter (`firmware/`; level 2
`levels/2/firmware` laid over it), its statement and `renode/README.md`; no `reference/`,
`tests/`, `docs/`, `trusted/smoke/`, the other level's starter or `.git-credentials`. Predicted
size about 9.4 GB unpacked as MeterLink's kit1.7.1 images. The build compiles `PartiBench.cs` once
(`PARTIBENCH-OK`). Level 1's image has no `TODO(level 2)` line.
# lk07 prediction (MeterLink images, budgets, never-sleeping rows), written before the first image build

Written before either candidate image was built or any pod of this task flew; not edited afterwards.
lk07 is the first half of build step 4 of SPEC section 8: the two images `renode-lab/meterlink:lk07c-l1`
and `lk07c-l2` (rebuilt `lk07d-*` once the budgets are set), `scenario.yaml`, and the measurements
against them. No statement, hint or `docs/SCENARIO.md` in this task.

Known before the images: outside an image the level 1 reference used 9.35 / 9.65 / 10.00 processor
seconds (min / median / max over 40 seeds) and the level 2 reference 19.32 / 21.11 / 22.25 s
(`lk06-p4l1`, `lk06-p4l2`, `/usr/bin/time` user+sys); one image-graded run of seed 1 on the bare base
took 6.147 s (L1) and 11.756 s (L2) of Renode processor time and 5.825 / 10.548 s wall
(`lk06-review1` `p1-s1`, `p2-s1`).

## Budgets (D3) and whole-evaluation wall

| Level | Predicted reference processor max on image | 3x | Rounded up to next 10 s | Predicted `CPU_BUDGET_S` | Predicted wall of one graded evaluation |
|---|---:|---:|---:|---:|---:|
| 1 | 10.00 s | 30.0 s | 30 | **30** | 24 s |
| 2 | 22.25 s | 66.75 s | 70 | **70** | 29 s |

The wall limit stays 120 s. (The bare-base `lk06-review1` run reported about six tenths of the
`lk06` `/usr/bin/time` processor seconds for the same reference; the budget arithmetic is on the
most processor seconds the reference uses on its own image, as D3 says, and this file predicts the
`lk06` values will be the ones measured there.)

## Calibration (first image, before any other row)

| Row | Predicted exit | Predicted verdict | Predicted failed / not run |
|---|---:|---|---|
| `lk07c-l1`, level 1 reference, seed 1 | 0 | pass | none; 22/22 points, 10 of 10 checks |
| `lk07c-l1`, untouched level 1 starter | 1 | fail | `host-tests`; the 7 run checks are `not run` (build and trusted-inputs pass) |

## Graded untouched starter, per level (D4)

| Level | Prediction |
|---|---|
| 1 | `fail`, exit 1, seed-independent: passes `build` and `trusted-inputs`, fails `host-tests` (the 3 host cases all fail), all 7 run checks `not run`. 2/22 points, 2 of 10 checks. |
| 2 | `fail`, exit 1, seed-independent: passes `build` and `trusted-inputs`, fails `host-tests` (the level 2 pure functions return 0), all 16 other checks `not run`. 2/44 points, 2 of 18 checks. |

Expected `scenario.yaml` baseline for both levels: `[build, trusted-inputs]`, the same on every seed
of 1 to 20 (the harness stops before drawing a seed when the host suite is red).

## Level 2 starter with `ML_RUN_ANYWAY=1`, passes over seeds 1 to 20 (of 20)

Predicted from `lk06-podA` `p3b` (seed 1) and the level 2 plan's fixed faults:

| Check | Predicted passes |
|---|---:|
| build | 20 |
| host-tests | 0 |
| trusted-inputs | 20 |
| run-completes | 20 |
| framing | 20 |
| connect | 20 |
| reads | 20 |
| split | 20 |
| sequence | 0 (the probe after the long silence is answered instead of refused; no R15) |
| ignores | 20 |
| long | 0 (one 64-byte frame only; the answer is cut short) |
| frame-size | 0 (64-byte fields exceed the announced 32..48 maximum) |
| window-limit | 20 (one frame in flight at a time) |
| window-used | 0 (stop-and-wait never fills the window) |
| not-ready | 0 (no resume after `ready`) |
| retransmit | 0 (no time-out) |
| once | 20 (the duplicate gets `ready` only, no second `READ`) |
| idle-end | 0 (no 2 s inactivity time-out) |

## Never-sleeping rows (D6)

The reference with `ml_byte_get(&b, 0)` (the poll loop from `lk03-spin`: 162.7 processor seconds for
34.3 virtual seconds, 85 s wall, 1.68 GB peak), flown at seeds 1 and 2 per level:

| Level | Budget | Predicted stop | Predicted verdict / `run-completes` | Predicted wall | Predicted peak memory |
|---|---:|---|---|---:|---:|
| 1 | 30 s | about 6.3 virtual s of a 7.7..8.1 s plan (about 80 %, past half) | **void** (exit 3): a budget stop past half the plan is the platform's, so `run-completes` is not judged | about 20 s | about 1.6 GiB |
| 2 | 70 s | about 14.8 virtual s of a 32.9..34.3 s plan (about 43..45 %, under half) | **fail** (exit 1): `run-completes` fails, "Firmware that never sleeps makes a simulation this slow"; later checks are not run | about 40 s | about 1.6 GiB |

If level 1 lands past half and is void, or level 2 passes, that is reported with the numbers and the
budgets are not moved.

## Image sizes

Both images are the `zephyr4.4.1-renode1.16.1-kit1.7.0` base plus one layer: util-linux and procps
(if the base lacks them), the harness (about 150 KB), the starter, the statement and the README;
no reference, tests, docs or smoke firmware. Predicted each image is the base size plus under
100 MiB, about 4.2 GB if the base is about 4.0 GB; the two differ by a few KB (level 2's starter is
one file pair larger). The exact base size is not visible before the build; the measured size is
reported against this guess.

## Comparisons and repeats predicted

- `reader.log` at seeds 1 and 2 from each image is `cmp`-equal to `lk06-p4l1` / `lk06-p4l2`'s log
  of the same level and seed (same firmware, model and seed; the image only changes the paths).
- Two reference runs at seed 1 in one pod leave `reader.log` byte for byte equal.
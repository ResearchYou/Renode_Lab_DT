# UndaVerde level 1: measurements

Pods: 2 CPU, 3 GiB limit, images `uv09c-l1` and `uv09d-l1` (they differ in one overlay comment).

## Image
The level 1 image adds under 1 MiB to the base `zephyr4.4.1-renode1.16.1-kit1.6.1`: `du` of the
filesystem reads 9269 MiB for both (runs `uv09-list`, `uv09-basesize`, image `uv09-l1`). The
first build took 36 s; a cached rebuild 10 s.

## Evaluation (one run is 60 virtual seconds, four controllers)

| case | total s | firmware build s | Renode s per seed | Renode CPU s | peak MiB |
|---|---|---|---|---|---|
| reference, 1 seed (`uv09d-ref-s1`) | 105 | 16 | 87 | 93 | 979 (pod) |
| reference, 1 seed (`uv09c-ref-s1`) | 106 | 16 | 89 | 94 | 983 (pod) |
| reference, graded, 2 seeds (`uv09d-rows`) | 203 | 17 | 98, 87 | 104, 92 | 881 (row) |
| starter, graded (`uv09d-rows`) | 18 | 17 | not run | - | 626..631 (row) |
| starter, run anyway (`uv09d-rows`) | 59 | 17 | 41 | 45 | 862..872 (row) |

Virtual time runs at 0.62 to 0.69 of real time.

## Why two seeds
The budget is 300 s wall for one evaluation. Two seeds took 203 and 208 s (`uv09d-rows`, `uv09c-rows`). A third seed would add about
95 s and leave no headroom. CPU budget per Renode run: 300 s; wall limit: 450 s.

## Repeatability
The reference at seed 1, flown in two different pods of one image, wrote the same bytes in all
18 evidence files (bus, console, io, lamp and plan files): `uv09d-ref-s1` against the
`reference@s1-again` row of `uv09d-rows`, and the same pair on `uv09c-l1`. Only `renode.log`,
which is not evidence, differs.

## Level 1 matrix (image `uv10-l1`, `uv10-rows`)

Built from 48ff1450, sha256:7130904642595d5a21925c98f1cb439decab0df14b75268f793cf900afd00b41.
48 rows in two pods (2 CPU, 3 GiB asked, pod peak 1.0 GiB), 2849 s wall for the first pod.
Every row flew as predicted in [uv10-prediction.md](uv10-prediction.md). Mutant rows and
`starter_anyway` run with `UV_RUN_ANYWAY=1`; `reference` and `starter` are graded. The reference
passes at seeds 1 and 2 and graded on two drawn seeds (211 s); its seed 1 flown twice
(`reference@s1-again`) left 22 of 22 evidence files byte-equal.

| row | failed checks, seed 1 | seed 2 | s (1 / 2) |
|---|---|---|---|
| `yellow_street_seconds` | host-tests, phase-order, cycle-split | host-tests, phase-order, cycle-split, pedestrian | 119 / 120 |
| `all_red_skipped_no_demand` | host-tests, phase-order, cycle-split | same | 119 / 120 |
| `overlap_one_tick` | conflict-free, phase-order, min-green, cycle-split | same | 119 / 118 |
| `bounce_counted` | pedestrian | same | 119 / 119 |
| `request_in_clearance_lost` | pedestrian | same | 118 / 118 |
| `clearance_constant` | host-tests, pedestrian | same | 118 / 119 |
| `walk_without_request` | host-tests, pedestrian | same | 119 / 119 |
| `startup_skipped` | startup-sequence | same | 119 / 118 |
| `green_below_min` | host-tests, min-green, cycle-split | same | 120 / 120 |
| `split_swapped` | host-tests, cycle-split | same | 119 / 117 |
| `cycle_plus_500` | host-tests, cycle-split | same | 121 / 119 |
| `lamp_yellow_off` | host-tests, phase-order, no-dark | same | 119 / 125 |
| `ped_green_during_main` | host-tests, conflict-free | same | 118 / 119 |
| `no_all_red` | host-tests, phase-order, cycle-split | same | 119 / 119 |
| `clearance_half` | host-tests, pedestrian | same | 118 / 120 |
| `startup_no_allred` | startup-sequence | same | 119 / 120 |
| `tick_changed` | run-completes, startup-sequence, phase-order, cycle-split, pedestrian | same | 75 / 75 |
| `tick_restored` | run-completes | same | 120 / 121 |
| `spin` | run-completes | same | 308 / 309 |
| `cfg_overwritten` | pedestrian | same | 119 / 120 |
| `starter` | host-tests | same | 18 / 18 |
| `starter_anyway` | host-tests, startup-sequence, conflict-free, phase-order, min-green, cycle-split, pedestrian, no-dark | same | 58 / 58 |

## The SysTick watch and the processor budget

The watch adds a hook per machine that runs only on a SysTick write (three at start-up): the
reference took 119 s a row against 114 s on uv09d-l1. A loop that never sleeps (`spin`, which
polls `uv_now_ms()`) is stopped at the budget of 300 s of processor time: run 290.5 s wall of the
450 s limit, whole evaluation 308 s, verdict FAIL on `run-completes`, no second seed. 308 s is 8 s
over the contract's "under 5 minutes". A `k_busy_wait` loop is slower still: 1.5 virtual s in 280 s
of processor time, polling the uptime 29 virtual s (`uv10-probe3`).

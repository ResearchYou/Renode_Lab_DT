# UndaVerde: measurements

## The three images (uv14)

Built from `bba25329`, tree clean; pods 2 CPU, 2 GiB. Listings `uv14-list-l1..3`.

| image | digest | `du` MiB | build s |
|---|---|---:|---:|
| `uv14-l1` | `sha256:9fecf21d68d0627d365968b708b7dd2ccaafb0f5d1a5bb91c570f73b3d9f89e3` | 9061 | 33 |
| `uv14-l2` | `sha256:8523156e3fcf967115f8bc2641d16c892226c40c700b91b2249e1c76d5b8325c` | 9269 | 315 |
| `uv14-l3` | `sha256:8e44131dad24513ad45a9a4674758a8be4283450744dc158a4e5391ff5e5fe21` | 9061 | 32 |

One evaluation, wall seconds of the grader / peak MiB of the row (`uv14-rows-l*`):

| firmware | level 1 | level 2 | level 3 |
|---|---:|---:|---:|
| reference, graded | 246 / 879 | 127 / 925 | 191 / 970 |
| never sleeps, graded | 150 / 872 | 173 / 965 | 224 / 935 |
| starter, graded | 17 / 637 | 18 / 607 | 18 / 620 |

The largest evaluation flown took 246 s of the 300. Whole pods peaked at 1.10 GiB.

Processor seconds of the reference's runs: level 1 97..120 (budget 135), level 2 107..129 (160),
level 3 148..181 (210). Level 3 seed 2 took 148 s in one pod and
179 s in another: processor seconds depend on the node and its load. A `spin`
run takes 0.95..0.98 wall s per processor second; the build, host suite and judging up to 19 s.

Level 1's evidence at 20 seeds equals `uv10-l1`'s, 440 of 440 files. A seed flown twice in one
pod writes the same bytes (22, 24, 24 files).

A second graded spin evaluation per image (`uv14-again-l1..3`, own seed) failed `run-completes` again
at its budget: rows of 148, 170 and 219 s.

## Level 1 matrix (image `uv14-l1`)

The same 48 verdicts and failing checks as `uv10-rows`.

| mutant | failing checks, seed 1 | seed 2 | s (1 / 2) |
|---|---|---|---|
| `yellow_street_seconds` | `host-tests`, `phase-order`, `cycle-split` | `host-tests`, `phase-order`, `cycle-split`, `pedestrian` | 133 / 130 |
| `all_red_skipped_no_demand` | `host-tests`, `phase-order`, `cycle-split` | the same | 116 / 133 |
| `overlap_one_tick` | `conflict-free`, `phase-order`, `min-green`, `cycle-split` | the same | 132 / 133 |
| `bounce_counted` | `pedestrian` | the same | 119 / 133 |
| `request_in_clearance_lost` | `pedestrian` | the same | 130 / 132 |
| `clearance_constant` | `host-tests`, `pedestrian` | the same | 125 / 133 |
| `walk_without_request` | `host-tests`, `pedestrian` | the same | 133 / 133 |
| `startup_skipped` | `startup-sequence` | the same | 128 / 135 |
| `green_below_min` | `host-tests`, `min-green`, `cycle-split` | the same | 119 / 133 |
| `split_swapped` | `host-tests`, `cycle-split` | the same | 131 / 132 |
| `cycle_plus_500` | `host-tests`, `cycle-split` | the same | 122 / 131 |
| `lamp_yellow_off` | `host-tests`, `phase-order`, `no-dark` | the same | 132 / 132 |
| `ped_green_during_main` | `host-tests`, `conflict-free` | the same | 130 / 131 |
| `no_all_red` | `host-tests`, `phase-order`, `cycle-split` | the same | 133 / 133 |
| `clearance_half` | `host-tests`, `pedestrian` | the same | 131 / 133 |
| `startup_no_allred` | `startup-sequence` | the same | 130 / 132 |
| `tick_changed` | `run-completes`, `startup-sequence`, `phase-order`, `cycle-split`, `pedestrian` | the same | 75 / 82 |
| `tick_restored` | `run-completes` | the same | 120 / 133 |
| `spin` | `run-completes` | the same | 146 / 151 |
| `cfg_overwritten` | `pedestrian` | the same | 119 / 133 |

The matrices of levels 2 and 3 and the margins of all three are in
[INSTRUCTOR.md](INSTRUCTOR.md).

## The three images (uv13)

Built from `62dc4319`, tree clean; pods 2 CPU, 3 GiB. Listings `uv13-list-l1..3`.

| image | digest | `du` MiB | build s |
|---|---|---:|---:|
| `uv13-l1` | `sha256:6cc8021772ec3fde135ea279195957cb0c3da84d548a99cb3dffe62b525abf0e` | 9269 | 38 |
| `uv13-l2` | `sha256:63f0eb1aa4e52eff35653665020ab895ef8f806b6642ad5d0c840b77b4613b54` | 9061 | 312 |
| `uv13-l3` | `sha256:629d945c2896d7a9b607dbb1efe06a2553fecf832b749eedb7cb9ee109c053b4` | 9269 | 32 |

One evaluation, wall seconds of the grader / peak MiB of the row (`uv13-rows-l1..3`):

| firmware | level 1 | level 2 | level 3 |
|---|---:|---:|---:|
| reference, graded (2, 2, 1 seeds) | 200 / 883 | 220 / 924 | 168 / 927 (seed 1), 167 / 929 (seed 2) |
| reference, one seed | 119 / 864, 109 / 867 | 127 / 858, 124 / 926 | as above |
| never sleeps, graded | 160 / 864 | 170 / 929 | 219 / 937 |
| never sleeps, one seed | - | 172 / 933, 169 / 928 | 221 / 926, 220 / 948 |
| starter, graded | - | 18 / 595, 17 / 693 | 18 / 603, 18 / 612 |
| starter, run anyway | - | 126 / 923, 118 / 921 | 166 / 964, 166 / 931 |
| mutants | - | 118..129 / 918..960 | 153..168 / 931..973 |

A whole pod (`lab run`) peaked at 0.97..1.02 GiB. Processor seconds of one reference run:
level 1 98..107, level 2 108..116, level 3 159 (budgets 150, 160, 210). The same seed flown in a
second pod wrote the same bytes in every evidence file (22, 24 and 24 files: `uv13-ref-l<n>`
against `uv13-pair-l<n>`), and level 1's are those of `uv10-l1` at seeds 1 and 2.

# Level 1 image of uv09 and uv10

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
The budget is 300 s wall for one evaluation. Two seeds took 203 and 208 s (`uv09d-rows`,
`uv09c-rows`). A third seed would leave no headroom. The processor budget was 300 s per run on
`uv10-l1`; from `uv13` it is per level (above).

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

## Level 2 reference (uv11)

Tree `reference/firmware-l2`, 90 virtual s, four controllers and the C# centre. Image base
`zephyr4.4.1-renode1.16.1-kit1.6.1`, pod 2 CPU. No level 2 image exists yet.

**Cost** (`uv11-cost`, seeds 1 and 2, Renode started by `labkit.resc.run_renode` as the grader
does): 137.2 / 136.1 s wall, 146.5 / 145.2 processor s, peak RSS 0.79 GiB; firmware build 16 s,
host suite 0.3 s, validator 0.05 s; pod peak 0.92 GiB. **The whole pass of two seeds took 290 s**
(`cmd_seconds`) of the 300 s an evaluation may take; one seed is about 154 s (16 + 1 + 137).
The other uv11 pods start Renode with its input at end of file: there a second processor spins
(279..316 processor s, 141..162 s wall, 2.6..2.8 GiB). Use the numbers above for budgets.

**Seeds 1..10 and 50001..50010** (`uv11-seeds-a`, `uv11-seeds-b`): 20 of 20 pass all 15 checks on
all four controllers; 2476 button interrupts for 2476 drawn edges. Seed 1 flown in two pods:
24 evidence files byte-equal (`renode.log` differs; it is not evidence).

| quantity | limit | twin worst | margin % | host worst |
|---|---|---:|---:|---:|
| offset from the grid ms | <= 5 | 1.6 | 68 | 0.11 |
| cycle length change ms | <= 6 | 2.4 | 60 | 0.01 |
| offset in silence ms | <= 5 | 1.2 | 76 | 0.11 |
| green band / plan MAIN | >= 0.75 | 0.999 | 33 | 1.000 |
| plan change, of 2 cycles | 1.0 | 0.574 | 43 | 0.574 |
| commanded green ms | 2500 | 1635 | 35 | 1634 |
| back in the wave, of 2 cycles | 1.0 | 0.524 | 48 | 0.524 |
| fail-safe flash ms | 200 | 1.0 | 99 | 0.003 |
| flash period ms | 50..200 | 98.8..101.2 | 49 | 100 |
| shortest green ms | >= 1000 | 1299.2 | 30 | 1300 |
| walk delay, cycles | 1.0 | 0.511 | 49 | 0.510 |
| yellow / all red / walk / clearance off ms | 15 / 10 / 15 / 10 | 1.2 | 88..92 | 0.001 |

The twin differs from the host model by more than 2 points where it counts milliseconds: the
loop runs on a 1 ms grid of this controller's own clock and c0..c2 get interrupts up to 400 us
late (for example `uv11-seeds-a` seed 2 c2: `24598000 MAIN_Y 1`, `24899200 MAIN_Y 0`, 301.2 ms;
`uv11-seeds-b` seed 50005 c1: `17503600 MAIN_G 1`, 1.6 ms after its grid point).

**Three faulted references** (`uv11-faults-3`, `trusted/mutations/l2`), seeds 1 and 2; the check
SPEC section 6 names fails on both seeds for each:

| patch | failed at seed 1 | seed 2 |
|---|---|---|
| `drift_not_corrected` | corridor-offset, slew-limit, plan-change, preemption, holdover-silence | the same and green-wave |
| `bad_crc_accepted` | phase-order, min-green, cycle-split, pedestrian, no-dark, bus-filter, slew-limit, green-wave, preemption, holdover-silence | min-green, cycle-split, pedestrian, no-dark, bus-filter |
| `preempt_cuts_ped` | min-green, pedestrian | the same |

## Levels 2 and 3 (uv12)

uv11's level 2 above is level 3 now. Runs: kit base image, 2 CPU 3Gi, Renode started as the grader
starts it. Study: `corridor.py --runs 1000` on the relay (`~/lab-runs/uv12/study1000.txt`): both
references 1000 of 1000 at three levels and both bases, 33 of 33 mutants caught by the named check
on every seed (16 at level 1, 13 at level 2, 4 at level 3), all alternatives pass.

**Level 2, seeds 1..10 and 50001..50010** (`uv12-seeds-a`, `uv12-seeds-b`): 20 of 20 pass each of
13 checks on four controllers; 2476 button interrupts for 2476 drawn edges. No limit is met with
less than 25 % to spare.

| quantity | limit | twin worst | margin % | host worst |
|---|---|---:|---:|---:|
| offset from the grid ms | <= 5 | 1.6 | 68 | 0.11 |
| cycle length change ms | <= 6 | 2.0 | 67 | 0.01 |
| offset in silence ms | <= 5 | 1.4 | 72 | 0.11 |
| green band / plan MAIN | >= 0.75 | 0.999 | 33 | 1.000 |
| fail-safe flash ms | 200 | 1.0 | 99 | 0.003 |
| flash period ms | 50..200 | 98.8..101.2 | 49 | 100 |
| shortest green ms | >= 1000 | 1593.2 | 59 | 1594 |
| walk delay, cycles | 1.0 | 0.527 | 47 | 0.527 |
| yellow / all red / walk / clearance off ms | 15 / 10 / 15 / 10 | 1.2 | 88..92 | 0.001 |

**Level 3** (`uv12-level3`): seeds 1, 8, 50004 and 50005 flown again give 24 of 24 evidence files
byte-equal to uv11's, each. So uv11's 20 runs stand; judged by the changed validator they pass
20 of 20 and no value differs (`~/lab-runs/uv12/table-l3.txt`).

**Faulted references** (`uv12-faults-l2`, `uv12-level3`), seeds 1 and 2; twin and host model give
the same verdict unless said:

| patch (level) | failed at seed 1 | seed 2 |
|---|---|---|
| `drift_not_corrected` (2) | corridor-offset, holdover-silence | the same and green-wave |
| `bad_crc_accepted` (2) | bus-filter, cycle-split, green-wave, holdover-silence, min-green, no-dark, pedestrian, phase-order, slew-limit | bus-filter, cycle-split, min-green, no-dark, pedestrian, phase-order |
| `fault_yellow_steady` (2) | fail-safe-flash | the same |
| `preempt_cuts_ped` (3) | min-green, pedestrian, preemption | min-green, pedestrian |
| `plan_change_mid_green` (3) | corridor-offset, holdover-silence, plan-change, slew-limit (host: also green-wave) | the same four and green-wave |

**Typed lines** (`trusted/tools/typed_lines.py`, `pace.py`'s rule; in brackets without comments):
level 1 to level 2 179 (165), level 2 to level 3 89 (84).

**Cost.** One evaluation is the build, the host suite and one Renode run per seed.

| level | virtual s | one seed s | two seeds s (measured, run) | pod peak GiB |
|---|---:|---:|---:|---:|
| 2 | 65 | 118 (`uv12-smoke`) | 219 (`uv12-cost-l2`) | 0.91 |
| 3 | 90 | about 154 (16 + 1 + 137) | 291 (`uv12-cost-l3`) | 0.95 |

A level 2 run took 99.5..111.5 s wall (106.1..118.1 processor s) over 23 reference runs, so two
slow seeds come to 16 + 1 + 2 x 111.5 = 240 s. Level 3 runs took 136..150 s.

## The pace rule and one seed (uv15)

Images `uv15-l1..l3` from `548d7fcf`. Every evaluation flies one seed with a budget of 200, 200 and
250 processor seconds; "Why two seeds" above is history. Reference seeds 1..10 and 50001..50010
and every matrix row but `spin` left evidence byte-equal to uv14's (level 1: 462 and 572 files,
level 2: 504 and 720, level 3: 504 and 288).

| level | reference processor s | reference evaluation wall s | `spin`: virtual s reached | `spin` evaluation wall s |
|---|---|---|---|---|
| 1 | 98.4 to 122.8 (23 runs) | up to 136 | 17.9 to 22.6 of 60 | 207 to 214 |
| 2 | 126.7 to 132.8 (23 runs) | up to 146 | 19.7 to 21.4 of 65 | 211 to 215 |
| 3 | 149.3 to 179.4 (25 runs) | up to 190 | 25.5 to 27.5 of 90 | 259 to 265 |

At most 0.987 wall s per processor s and 19.3 s of an evaluation outside the run, so a level 3 run
that uses its whole budget ends at about 266 s.

## On-target mutants (uv16)

The six rows on `uv15-l1..l3` (no image built), `UV_RUN_ANYWAY=1`; runs `uv16-rows-l1..l3`. `host-tests` passed in all six.

| mutant (level) | failing checks, seed 1 | seed 2 | s (1 / 2) |
|---|---|---|---|
| `ped_green_during_main_on_target` (1) | `conflict-free` | the same | 119 / 119 |
| `bad_crc_accepted_on_target` (2) | `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `slew-limit`, `green-wave`, `holdover-silence` | `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter` | 130 / 129 |
| `plan_offsets_rotated_on_target` (3) | `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `plan-change` | the same | 158 / 155 |

`labkit.matrix compare` of uv15's matrix batches with these: 21, 16 and 7 mutants, mismatch 0.

## The ends of the ranges (uv17)

Images `uv17-l1..l3` from `1f27b292`: `startup-sequence` and `fail-safe-flash` allow 5 ms beyond each end of a stated range, and the flash
after RESET is counted from RESET. The whole matrix flew again: 73, 63 and 45 rows, none void. All 21, 16 and 7 mutants fail a check of
the run and the three pass rows of each level pass, `ranges_low` and `ranges_high` among them.

One row differed from its prediction ([uv17-prediction.md](uv17-prediction.md) said none would): `tick_changed` at level 2 passes
`startup-sequence` now. It doubles the start-up flash of 1250 ms to 2501 ms, which is 1 ms over the range and inside the new
allowance; ten other checks still fail it. EXPECTED says so since.

20 seeds of the reference a level: no worst value and no worst draw moved against `uv15`. Two runs of seed 1 leave the same 22, 24
and 24 evidence files byte for byte (`renode.log` differs; it is not evidence).

## No memory the board lacks, a jump to nowhere (uv18)

Images `uv18-l1..l3` from `5fb8d66a`: labkit 1.8.0, and the machines lose the memory banks of Renode's STM32F4 platform file that the
board does not have. The whole matrix flew: 58, 48 and 30 rows, the new
`jump_to_nowhere` at two seeds a level among them, none void. All
22, 17 and 8 mutants fail a check of the run, the pass rows pass, mismatch 0.

`jump_to_nowhere` calls address 0x60000000, where the platform file had RAM up to `uv17`. The run now ends at once and
`run-completes` names the address.

`spin` and `spin-graded` (a loop that never sleeps) used the whole of the new budgets, 220, 270 and 320 s, and had reached at most 18.7
of 60, 27.0 of 65 and 26.5 of 90 virtual seconds: less than half, so they fail and are not void.

20 seeds of the reference a level (`~/lab-runs/uv18s` beside the matrix): all pass, and no worst value of the 52 limits and no worst
draw moved against `uv17`. Processor time did: 121 to 152, 141 to 207 and 192 to 282 s. The slowest runs of every level are the first of
the flight, when all pods were busy; the last ones of the same pods took a fifth to a third less. The seed is not the cause: the
same 20 took at most 147, 179 and 213 s on `uv17`.

## Busy limit, a loop that yields, clearer R5 and R6 (uv20)

Images `uv20-l1..l3` from `c0f46ef1`: labkit 1.9.0, the busy limit of 60 % (INSTRUCTOR.md), the row `poll_yield`, and R5 and R6 in clearer
words. The whole matrix flew: 142 rows, none void. All 23, 18 and 9 mutants fail a check of the run, the pass rows pass, mismatch 0.

`spin` ends at the first mark after 74 to 112 s of processor time (the whole budget before). `poll_yield` uses the budget, 230, 315 and
425 s, has come 1.0, 1.5 and 1.5 virtual seconds, and fails.

20 seeds of the reference a level (`~/lab-runs/uv20s` beside the matrix): all pass, and the 52 worst values and their draws are those of
`uv18`. At seeds 1 and 2 every evidence file is that of `uv18` to the byte. Processor time of a run: 122 to 167, 138 to 213 and 190 to 288 s.

## The green wave accepts what the grid rule accepts (uv21)

Images `uv21-l1..l3` from `1becacc3`: the green band may begin up to 8 ms after the platoon (until now not after it at all), and a green
cut at exactly the stated minimum of 1000 ms is accepted at levels 2 and 3; labkit and statements are those of `uv20`. The whole matrix
flew: 146 rows, none void. All 23, 18 and 9 mutants fail a check of the run, the pass rows pass, mismatch 0.

Every line of the [prediction](uv21-prediction.md) came true. `grid_edge` (controller 0 is 3 ms early, the others 3 ms late) passes at
both seeds of levels 2 and 3; its band begins 3.7 to 4.4 ms after the platoon and MAIN is at most 4.2 ms off the grid (limit 5).
`ranges_low` cuts greens at 1000 ms and passes. `slew_too_fast` still passes `green-wave` at seed 2 and fails two other grid checks.

20 seeds of the reference a level (`~/lab-runs/uv21s` beside the matrix): all pass, and the 52 worst values and their draws are those of
`uv20`. New are the two rows of the band's start: 1.1 and 1.3 ms before the platoon at the worst. At seeds 1 and 2 every evidence file is
that of `uv20` to the byte. Processor time of a run: 121 to 150, 129 to 164 and 191 to 233 s; the most ever taken is still `uv20`'s, on a
full cluster.

## A loop that begins late is the firmware's, a reset starts the program again (uv22)

Images `uv22-l1..l3` from `80e896cf` (labkit 1.12.0): a run stopped at its processor budget is judged by what the slices cost, a reset of a
controller starts its program again, and the statements answer what the readers of `uv20` asked. The whole matrix flew on 2 January
(`~/lab-runs/uv22mx`): 158 rows, none void, mismatch 0. All 25, 20 and 11 wrong programs fail a check of the run; the 3, 4 and 4 correct ones pass.

| | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| dearest accepted run, Renode's processor time | 140 s (`reference@s1`) | 154 s (`ranges_high@s1`) | 203 s (`grid_edge@s2`) |
| budget | 230 s | 315 s | 425 s |
| `loop_late` stops at | 42 of 60 s | 58.5 of 65 s | 72 of 90 s |
| `reset_loop_late` stops at | 30 s | 32.5 s | 45 s |
| highest busy share of an accepted run (limit 60 %) | 1.3 % | 1.5 % | 1.5 % |

Every line of the [prediction](uv22-prediction.md) came true; level 1's loop ends at 42 s and not at 45 s. At level 2 the loop has used up nine
tenths of the plan when the budget ends it: a machine a little faster would let it through ([NEXT-TAG.md](NEXT-TAG.md)). At seeds 1 and 2
every evidence file of the reference is that of `uv21` to the byte.
The margins were taken again over 20 seeds a level (`~/lab-runs/uv22s` has the 18 that are not in the matrix): all 54 further runs pass and no value in
[margins.json](margins.json) differs from `uv21`'s.

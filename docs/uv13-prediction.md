# uv13 prediction, written before the first image build (2026-12-27 about 15:00)

Host model for the rows (`corridor.py`; the lower level's solution is modelled by switching off
the level's new behaviour in the model's controller) and uv12's twin runs for the reference and
the two twin-flown level 2 and 3 faults. No image of this task exists yet.

Short names: H host-tests, CO corridor-offset, SL slew-limit, GW green-wave, HS holdover-silence,
FF fail-safe-flash, BF bus-filter, PC plan-change, PR preemption, CS cycle-split, MG min-green,
ND no-dark, PE pedestrian, PO phase-order. Every check of the level that is not named passes.
"not run" means every run check after a red host suite. Faults whose host suite is red are flown
with `UV_RUN_ANYWAY=1`.

## Level 2 rows

| firmware | seed 1 | seed 2 |
|---|---|---|
| reference | pass | pass |
| starter, graded | H fail; run checks not run; build, trusted-inputs pass | the same |
| starter, run anyway | H CO GW HS FF fail (BF, SL pass) | the same |
| never sleeps | run-completes fail; run checks not run; H pass | the same |
| bad_crc_accepted | H BF CS GW HS MG ND PE PO SL fail | H BF CS MG ND PE PO fail |
| drift_not_corrected | CO HS fail | CO GW HS fail |
| fault_yellow_steady | FF fail | FF fail |

## Level 3 rows

| firmware | seed 1 | seed 2 |
|---|---|---|
| reference | pass | pass |
| starter, graded | H fail; run checks not run; build, trusted-inputs pass | the same |
| starter, run anyway | H CS CO SL GW HS PC PR fail | the same |
| never sleeps | run-completes fail; run checks not run; H pass | the same |
| plan_offsets_rotated (new, in `plan_decode`) | H CO SL GW HS PC fail | the same |
| plan_change_mid_green | CO SL HS PC fail | CO SL GW HS PC fail |
| preempt_cuts_ped | MG PE PR fail | MG PE fail |

The task expects the untouched starter to pass the lower level's checks and fail every new
positive one. Two points where the model says otherwise: BF and SL are passed by a level 1
solution (it ignores the bus and keeps a steady cycle), and at level 3 CS, a level 1 check,
fails a level 2 solution because the grader judges MAIN green against the new plan.

## Level 1

Reference at seeds 1 and 2: pass, evidence files equal to uv10's. `spin`: run-completes fail,
second seed not flown.

## Processor budgets (1.3 x the reference's worst processor seconds, up to 10 s)

| level | worst measured | from | budget | wall limit |
|---|---:|---|---:|---:|
| 1 | 108.567 | uv10-refseeds, reference@s50001 | 150 | 210 |
| 2 | 118.95 | uv12-seeds-b, s50008 | 160 | 220 |
| 3 | 160.01 | uv12-level3, s8 | 210 | 270 |

## Cost (wall seconds of one evaluation)

| level | reference | never sleeps |
|---|---:|---:|
| 1 (two seeds) | 208 | 165 |
| 2 (two seeds) | 225 | 175 |
| 3 (one seed) | 160 | 225 |

## Typed lines from starter to reference (pace.py)

Level 2: about 170 (frame.c 25, control.c 145). Level 3: about 80 (frame.c 18, control.c 63).

## Image sizes

Each image adds under 1 MiB to the base: `du` about 9269 MiB, as `uv10-l1`.

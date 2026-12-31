# ss06 prediction, written before the first `lab build`

Written 31 December 2026, 14:58 local (see the file's timestamp). Base image
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.9.0` (ss05 also flew on
kit1.9.0). Basis: ss05 `ss05-d` graded runs (stdin held open by `run_renode`):
level 1 reference seed 1 used 14.674 processor s and wall 14.993 s; level 2 reference seed 1
used 21.279 processor s and wall 21.541 s. ss05's `run_cluster.sh` rows (25.7 and 38.4 s) had
stdin at `/dev/null`, which costs Renode console polling time.

## Images and build

| Level | First build predicted | Budget in the first image | Final budget predicted |
|---:|---:|---|---:|
| 1 | 30..60 s | none (wall 900 s) | about 3 x the dearest accepted row, next 10 s; expected 200..300 s if the poller is accepted |
| 2 | 40..90 s | none (wall 900 s) | about 3 x the dearest accepted row, next 10 s; expected 600..800 s if the poller is accepted |

## Reference, seeds 1 to 20 (one evaluation = build + host suite + Renode)

| Level | `cpu_seconds` least / median / most | Whole evaluation wall |
|---:|---|---|
| 1 | 12 / 14 / 17 | 45..65 s |
| 2 | 18 / 21 / 25 | 60..85 s |

## Untouched starters, graded, seeds 1 to 20

- Level 1: fail 2/23 at every seed; passes `build` and `trusted-inputs`, fails `host-tests`
  (stubs return zeros), no run check is reached.
- Level 2: fail 9/35 at every seed; passes `build`, `host-tests`, `trusted-inputs`,
  `run-completes`, `no-loss`, `enable`; fails `answers`, `position`, `home` as in ss05 and
  now also `reported`, `soft-limit`, `pause`, `deadline`, `path`, `stop`, `slip`, which had
  judged nothing because the home was never answered. Row 45..65 s.

## Never-sleeping rows (D4), seeds 1 and 2

Every row is made from the level's reference as a patch under `~/lab-scratch/ss06/spin/`
(not in the tree). Expectation before any flight:

| Row | Level | Expected design | Expected checks | Expected Renode CPU s | Expected finishing |
|---|---:|---|---|---:|---|
| `idler` | 1, 2 | a counting thread at the lowest preemptible priority; the rest sleeps as the reference does | correct, passes all | 25..70 (L1), 90..220 (L2) | finishes the plan |
| `polls_clock` | 1, 2 | the timer interrupt replaced by a thread that reads `ss_now_us()` until the next step is due, no sleep | correct if interval jitter stays inside the rotor and deadline margins (it should: 1 us poll against 20 us quantum); passes all | 40..90 (L1), 150..280 (L2) | finishes the plan |
| `polls_switch` | 2 | the slow home approach reads the switch without sleeping between two steps | correct, passes all | 25..60 | finishes the plan |
| `poll_yield` | 1, 2 | `polls_clock` with `k_yield()` in the loop | correct, passes all; `k_yield()` keeps the loop ready, so cost is about `polls_clock` (possibly cheaper if the idle thread reaches `WFI`) | 40..90 (L1), 150..280 (L2) | finishes the plan |

No row is expected to be stopped by a budget; no row is expected to fail a check. If a poller
fails a timing check it is not an accepted design and does not set the budget.

## Mutant sets after A1

On the host model (seeds 1..20) four rows change, all by checks that had judged nothing:
`always_refused` gains `no-loss`, `enable`, `pause` at both levels; `pulses_without_enable` gains
`pause` at both levels. No other mutant, alternative or accepted design changes its set; the
reference and every accepted design still pass every seed.

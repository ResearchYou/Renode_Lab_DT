# ss06: where the build differs from SPEC

## A1: a check that found none of its situations fails

SPEC section 5 gives each run check a "Positive condition". `stage.evaluate` now counts the
situations it judged for every run check. A check with no `bad` line and no situation judged
fails with one plain sentence that names what the firmware did not do (or why nothing could be
judged), e.g. `no line move could be judged: the home before it was never answered`.

The set of failed checks of every mutant in SPEC section 6 stays the same or grows only by checks
that had judged nothing. Rows whose set changes (over seeds 1..20 and 1..1000, host model):

| Row | Level | Failed before | Failed after |
|---|---:|---|---|
| `always_refused` | 1 | answers, position | answers, position + `no-loss`, `enable`, `pause` |
| `pulses_without_enable` | 1 | enable, position | enable, position + `pause` |
| `always_refused` | 2 | answers, home, path, position, slip, stop | those + `no-loss`, `enable`, `pause` |
| `pulses_without_enable` | 2 | answers, enable, home, path, position, reported, slip | those + `pause` |

`no-loss`, `enable` and `pause` are each new only for a firmware that took no real step (no
`STEP` line for `no-loss` and `enable`; no step with `ENABLE` high for `pause`), so each had
judged nothing before. No other mutant, no red-team row, no alternative and no accepted design
changes its failed set or its result.

The level 2 starter (the level 1 solution with the empty `ss_home`) now fails, besides
`answers`, `position` and `home`, the checks that had judged nothing because the home was never
answered: `reported`, `soft-limit`, `pause`, `deadline`, `path`, `stop`, `slip`. It passes
`build`, `host-tests`, `trusted-inputs`, `run-completes`, `no-loss`, `enable`: 9 of 35 points
(was 26 of 35 in ss05).

The sentences a participant reads for that starter:

- `reported`: `no answer could be judged: the home before it was never answered`
- `soft-limit`: `no soft-limit decision could be judged: the home before it was never answered`
- `pause`: `no reversal could be judged: the home before it was never answered`
- `deadline`: `no move could be judged: the home before it was never answered`
- `path`: `no line move could be judged: the home before it was never answered`
- `stop`: `no stop request could be judged: the home before it was never answered`
- `slip`: `no slip move could be judged: the home before it was never answered`

For the mutants that took no step: `no-loss` and `enable` say `no step could be judged: the
firmware never moved an axis` and `no step could be judged: the firmware never pulsed STEP`;
`pause` says `no reversal could be judged: the firmware never turned an axis round`.

## Other differences

- Base image kit1.9.0 (ss05 also flew on kit1.9.0; earlier steps on kit1.8.0 or earlier).
- `firmware/src/ss_bench.c` defines `BENCH_GPIOC` and `BENCH_GPIOD` instead of redefining the
  chip header's `GPIOC`/`GPIOD`: the build of every tree has 0 warnings.
- No busy limit on Renode (`run_renode(busy_limit=...)`): a firmware that waits for its next step
  in a loop is a correct design here if its steps are right. Budgets follow SPEC section 5
  ("Completion and the processor budget"), three times the dearest accepted design (references
  and never-sleeping rows together), up to the next 10 s: 410 s at level 1 (`poll_yield` 135.3 s)
  and 430 s at level 2 (`polls_clock` 140.1 s); the wall limit is above twice the budget (930 s,
  1080 s). Never-sleeping rows are in [MEASUREMENTS.md](MEASUREMENTS.md).

# UndaVerde level 1: instructor notes

## Run it
The participant writes `src/seq.c`, `src/plan.c` and `src/control.c`. `tests/run.sh` checks the
pure functions on the host. Run builds the three files into the harness's firmware and flies two
random seeds. `UV_SEED=N` flies one seed; `UV_RUN_ANYWAY=1` keeps going after a red host suite
(matrix use only). The grader is [trusted/tools/grade.py](../trusted/tools/grade.py); what it
trusts is in [TRUSTED.md](TRUSTED.md), cost in [MEASUREMENTS.md](MEASUREMENTS.md).

## Reading a result
- Every failed check names the seed, the controller, the measured value and the limit.
- A red host suite ends the run before Renode: the run checks read "not run".
- A firmware event that never happened fails its check. A missing trusted log voids the run.
- `SysTick reload changed` in run-completes means student code reprogrammed the tick.

## Scoring and baseline
18 points in 11 checks. The untouched starter, graded, scores 2: `build` and `trusted-inputs`,
which is the declared baseline. With `UV_RUN_ANYWAY=1` it also passes `run-completes` and
`no-dark` (all red is not dark), and every other run check fails.

## Proven mutants (image `uv09c-l1`, seeds 1 and 2)
Patches on the reference are in [trusted/mutations](../trusted/mutations/EXPECTED).

| mutant | fails |
|---|---|
| clearance_half | host-tests, pedestrian |
| bounce_counted | pedestrian (host suite green) |
| tick_changed | run-completes, startup-sequence, phase-order, cycle-split, pedestrian |

`tick_changed` costs more than run-completes: doubling the tick period doubles every time the
firmware measures.

## Where participants get stuck
The ordered hints are in [hints-l1.md](hints-l1.md). Frequent ones to expect: not debouncing the
button, a clearance computed from the wrong width, and a loop that never re-reads the clock.
These are guesses: no persona or learner round has been run.

## Open before release
- 13 of the 16 level 1 mutants of the SPEC are not written; no attack firmware was flown.
- `phase-order`, `min-green` and `cycle-split` require an event somewhere in the run, not from
  each controller. `conflict-free` requires it from each.
- No persona round and no `docs/margins.json`.
- The IDE image was not built, so its Run button and quick check are untried.
- Level 2 is not started; its frame code is in [reference/l2-parts](../reference/l2-parts/README.md).

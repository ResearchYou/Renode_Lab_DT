# SteadyCut trusted model, tools, host suite, references and harness (steps 1 to 4)

## Files

| File | What it is |
|---|---|
| `trusted/renode/MotorPlant.cs` | the twin: plant, plan, `motor.log` in virtual time (step 1, unchanged in steps 2 and 3) |
| `trusted/model/motor.py` | THE host model (D1): copied from the hub at `e18158fc`; draw, plant, firmware policies, rows, `evaluate`, study; `LAT_OC_US=1`, `BOOT_US=64`, `TICK_US=1000.27` and a tick phase drawn per run from the seed |
| `trusted/model/test_motor.py` | the hub's tests (39) and the D1/D2/D3 tests (1000-seed draw guarantees through the plan text, phase generator, predicted idle) |
| `trusted/tools/judge.py` | judges a flown `motor.log` with `motor.evaluate` and `idle` from `LOAD`; void where a trusted line is missing (a complete run without `LOAD` is void); compares a variant's model log |
| `trusted/tools/proof.py` | a level's seeds: passes per check, worst of every quantity with seed/margin and the model's worst, cost, the repeated pair |
| `trusted/tools/rows.py` | a variant's flown rows beside the model's rows |
| `trusted/tools/phases.py` | D4: each wrong row and alternative at seeds 1..20 with the five tick phases |
| `trusted/tools/gen_plan.py`, `gen_measure_plans.py`, `gen_resc.py` | plans and the Renode script (import the tree's model) |
| `trusted/tools/run_cluster.sh`, `stage.sh` | pod build/fly; stages references, alternatives, wrong patches, on-a-limit trees and plans |
| `trusted/tools/mt05_study.py` | D2's four shapes and Q3's model part |
| `trusted/tools/q3_twin.py` | Q3 per-seed stop latencies on the twin |
| `trusted/tools/grade.py`, `table.py` | the grader (sandbox, host suite, trusted inputs, budget, judge, graded result) and its check/weight table |
| `trusted/native/suite.py`, `driver.c` | the grader's host suite through `labkit.hostjudge`: 16 cases at level 1, 23 at level 2 |
| `scenario.yaml` | id `stm32f4-steadycut`, title "SteadyCut: the drive of a spindle motor", checks in `motor.ORDER`, baseline `[build, trusted-inputs]`, evidence `motor.log` |
| `levels/2/firmware/` | level 2's starter: level 1's reference (`src/steadycut.c`, `src/sc_pure.c`) plus stubs of `sc_limit_step` and `sc_stalled` |
| `ide/problem/problem.md`, `levels/2/problem/problem.md` | the two statements (level 1 138 lines by `wc -l`, 139 when the last line is counted; level 2 145/146); `tests/test_statements.py` checks every check name, number against `motor.py`, worked example and log excerpt |
| `docs/hints-l1.md`, `docs/hints-l2.md` | the hint ladders (10 and 11 hints, each naming a check) |
| `docs/SCENARIO.md`, `docs/INSTRUCTOR.md` | design, check table with weights/evidence/can-write, budget ratios, known limits, persona questions |
| `docs/mt08-prediction.md`, `docs/SPEC-DELTA-mt08.md` | mt08's predictions before the flights and the mt08 report of what changed and was measured |
| `docs/margins.json`, `tests/margins.py` | lab.margins/1 over the reference rows at seeds 1..20 a level on `mt07-l1`/`mt07-l2`, written by `tests/margins.py` from the mt08 batches (`mt08-margins-l1`, `-l2`), whose labels are `reference@s<seed>` |
| `renode/README.md` | the emulated hardware for the participant (no model or plan) |
| `docker/Dockerfile`, `docker/scripts/entrypoint.sh` | one scenario image per level from `zephyr4.4.1-renode1.16.1-kit1.10.0` (labkit is the base image's); `/workspace/scripts/entrypoint.sh` runs `grade.py` |
| `firmware/tests/run.sh`, `test_pure.c` | the participant's host suite and runner: 16 cases at level 1, 23 at level 2 (16+7); no case pins a free choice of D6 |
| `reference/firmware-l1/`, `-l2/` | the references in the student's two files (`sc_pure.c`, `steadycut.c`); no reference is in any image |
| `reference/alternatives-l<N>/<name>/` | accepted alternatives as full sets of the student's files; level 2 has six (not `limit_on_the_line`, which moved in D3) |
| `trusted/mutations/l<N>/*.patch` | wrong firmware patches on the level's reference, including the four `*_on_target` patches (`table_one_wrong_on_target`, `unit_wrong_by_pole_pairs_on_target` at both levels) whose fault is under `#if defined(__arm__)` only |
| `docs/on-a-limit/limit_every_10ms_same_step.patch` | the on-a-limit patch (not a mutant, no EXPECTED row), applies to `reference/firmware-l2` |
| `trusted/smoke/on-a-limit/l2/limit_on_the_line/` | the level 2 design on the speed-band limit's line (D3), no EXPECTED row rests on it |
| `tests/data/l1s1-plain.*` | committed excerpt of an mt04 flown log and its plan (old plan, kept for `test_tools.py`) |
| `tests/data/l1s1-reference.*`, `l2s1-reference.*`, `l1s1-commands_read_every_100ms.*` | committed excerpts of the new plans (model logs of seed 1) the grader's tests read |
| `tests/test_grade.py` | the grader's rules on those excerpts and a fake sandbox: complete pass, failed check, void, budget stop with and without load over the limit, busy limit, red host suite |
| `tests/test_motor_verdicts.py`, `tests/data/mt07-before.tsv` | D2: the failed set of every wrong firmware and never_sleeps at seeds 1 to 20 is the same before and after the reason text (800 runs); the failed precondition names the condition and time |
| `tests/pack_rows.py` | the pack an image of record flies (`--part record`: matrix, 20 reference seeds, starter); its older parts: the matrix packs (`--part matrix`), never_sleeps rows (`--part b2`), the proof pack (`--part proof`, 21 rows a level), the kit-labelled margin pack (`--part margins`, `reference@s<seed>` and `reference@s1-again`), the graded pack (`--part graded`) and named on-target rows (`--part named --names ...`) |
| `tests/test_on_target.py` | the four `*_on_target` patches hold their fault under `__arm__` only and pass the host suite on each patched reference |
| `tests/margins.py` | writes `docs/margins.json` from the reference rows of a flight (`margins.py OUT COMMIT TAG`) |

## The host model's changes from the hub (D1 to D3)

- `LAT_OC_US` 5 -> 1 (measured, mt03-q3); `BOOT_US` 200 -> 64 (measured, mt03-q3).
- `TICK_US` 1000 -> 1000.27 (measured, mt03-plain-q2: fit of tick B lines
  1000.268/1000.271/1000.274 on l1s1/l1s2/l2s1; quoted lines in `docs/SPEC-DELTA-mt04.md`). The
  phase is `random.Random(seed * 7919 + level * 104729 + 12345).uniform(0, TICK_US)`, its own
  generator, so `draw` does not move; `simulate` accepts `phase_us` for the D4 table.
- `draw`: two `cmd 0` stops at both levels, each ending a running stretch (a nonzero command at
  least 700 ms before the stop, no stop between); the last stop is on the `t1 + 50 ms mod 100 ms`
  grid and the plan ends 50 ms after it (D1, mt05; it replaces mt04's vacuous second stop 50 ms
  after the first). Level 2's drawn raise is the fixed shape `load 32`, `cmd 1700`, 200 ms later
  `cmd 4200` (D2; unchanged in mt05: none of D2's four shapes met all three conditions, see
  `docs/SPEC-DELTA-mt05.md`).
- `predicted_load` and `evaluate`'s `idle` check: plain 0.020, `look_us==200` 0.083, never
  sleeping 1.0; `simulate` writes `STAMP` and `LOAD` with those shares; limit 0.50.
- `CHECKS_1`/`CHECKS_2` include `idle`; `NOTHING["never_sleeps"]` stops the bridge and logs load
  1.0; `evaluate` unchanged otherwise; no limit moved.
- `sc_stalled` takes integer microseconds (the tick time is fractional now).

## Tools and checks

`judge.py` keeps the model's reading order and adds `idle` (after `run-completes`). A truncated
log loses its cut last line; a missing `INIT`, `END`, `STAMP`, planned `C` event or `LOAD` line
is void; an absent firmware event is a FAIL. `proof.py` prints the same margins table as the
proof runs in `docs/MEASUREMENTS.md`; rows and pair comparison are as specified. Tests:
`tests/test_tools.py` on the committed excerpt; `tests/test_host_suite.py` for the host suite.

## References (D5, D6)

Level 1: `sc_commutate` (table of the six codes, reverse swaps), `sc_rpm` (12 edges a turn,
`5_000_000 / max(t, 100)`), `sc_pi_step` (error gain 24/100 and integral 1/420, clamp 0..1000,
held does not integrate), the application: Hall interrupt updates the edge period and commutates;
a 1 ms timer reads the command, runs the speed law (held at the duty clamp only at level 1) and
drives the bridge through `sc.h`; stop turns the bridge off with zero duty; a direction change
starts at duty 0.

Level 2 adds `sc_limit_step` (bound + (limit - mA)/20, clamp 0..1000, negative limit a floor)
and `sc_stalled` (`(now - last) < 0x80000000 && (now - last) > limit`); the application adds a
1 ms current look (target 2800 mA, ceiling and floor, duty between them, ceiling capped at
`duty + 70`), anti-windup against the duty, the ceiling and the floor, a stall trip at 60 ms,
an invalid Hall code trip in the edge handler, latched `tripped`, and restart on the next
nonzero command. Both levels take `irq_lock` around the tick's commutate write (see the mt04
failure note in `docs/SPEC-DELTA-mt04.md`).

Typed lines by `pace.py`: level 1 `sc_pure.c` 43 + `steadycut.c` 96 = **139**; level 2 from
level 1's reference plus stubs `sc_pure.c` 14 + `steadycut.c` 51 = **65**.

## Host suite

`bash firmware/tests/run.sh` (`SC_LEVEL=1|2`, `SC_PURE=file`): 16 cases at level 1
(`sc_commutate` 9, `sc_rpm` 3, `sc_pi_step` bounds/held/integrates 4), 23 at level 2 (plus
`sc_limit_step` 4 and `sc_stalled` 3). The starter's stubs fail the suite (level 1 3 of 16 cases
pass by accident, level 2 6 of 23, exit nonzero); the references pass 16 of 16 and 23 of 23.
Level 2's starter (level 1 reference plus stubs) fails the level 2 suite at 19 of 23 (the four
level 2 cases of the limiter and the stall are red). The grader's trusted suite
(`trusted/native/suite.py` through `labkit.hostjudge`) has the same 16/23 cases, returns raw
values only, and is red on both starters (level 1 4 of 16, level 2 7 of 23) and green on both
references (16 of 16, 23 of 23).

## Harness and image (mt05)

The grader `trusted/tools/grade.py` takes only `src/sc_pure.c` and `src/steadycut.c` from
`/workspace/firmware` over the level's own given tree (`/workspace/harness/level/firmware`), builds
it with west in a `labkit.sandbox` as the participant user, runs the trusted host suite through
`labkit.hostjudge`, compares the trusted files (`trusted-inputs`), then draws or replays
(`SC_SEED`) a seed, writes its plan and flies one Renode run under the level's processor budget
with `labkit.completion` and `labkit.resc.run_renode`; `motor.log` (and `plan.txt`, console and
Renode logs) are copied to `/workspace/output`; the run is judged by `trusted/tools/judge.py`
(`motor.evaluate` plus `idle` from `LOAD`). A red build or red host suite ends the run
(`SC_RUN_ANYWAY=1` flies anyway and is recorded in `results.run_info.matrix_only`). A budget stop
fails `run-completes` when no pace mark had been read and `idle` when the load is over that
check's limit, and is void otherwise. The Dockerfile builds one level per image from
`10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0`; it copies only the named
harness files, the level's starter and the statement, never `reference/`, an
alternative, a wrong patch, `.git-credentials` or the model's plan. The image's `/workspace`
holds the participant tree in `/workspace/firmware` (`firmware_seed` the same), the statement in
`/workspace/problem` (`problem_seed` the same), the README in `/workspace/renode` and the entry
in `/workspace/scripts/entrypoint.sh`; `/workspace/harness` is root's alone (`drwx------`).
`scenario.yaml`'s `evidence_files` is `motor.log`. The tables and the budget are in
`docs/MEASUREMENTS.md` and `docs/SPEC-DELTA-mt05.md`.


## mt07: images of record and what changed after mt06

- **D1.** `trusted/tools/grade.py` `CPU_BUDGET_S` was `{1: 95.0, 2: 155.0}` until mt09 (now 80 and 180) (commit `b2f19fca`,
  only that number; level 2 was 140.0).
- **D2.** `trusted/model/motor.py` `evaluate` returns a fifth element per check (a sixth since mt10: the virtual time of the value): a reason
  sentence when a precondition besides the number failed, with the condition and virtual
  time; `trusted/tools/grade.py` prints it. `PRE_US`, `START_US`, `STOP_PRE_US`,
  `OVER_WINDOW_US` and `BAND_SAMPLES` are named constants for the literals already in
  `evaluate`; no verdict or value changed (verified by `tests/test_motor_verdicts.py`,
  800 runs equal to `tests/data/mt07-before.tsv`).
- **D3-D5.** Statements, hints, `docs/SCENARIO.md`, `docs/INSTRUCTOR.md`,
  `docs/SPEC-DELTA-mt07.md`; `tests/test_statements.py` 19 passed.
- **D7.** Images of record `renode-lab/steadycut:mt07-l1`
  (`sha256:fbf9cc2146820c90c4e413ad9ae265e2257d9f1264017313cea15f1c93e0116f`, 27.1 s) and
  `mt07-l2` (`sha256:d11eeace7d50e620b2280dded7eeda9dd536856751ee7e9e8e31ad839e286df1`,
  338.4 s), both from clean commit `9b1108e3`. The full suite before the build was
  `114 passed in 596.13s`.
- **D8.** `docs/margins.json`: smallest margins 52.0 % (L1 `overshoot`, worst 3.84 % at seed
  5) and 33.8 % (L2 `peak-current`, worst 5.955 A at seed 14); no margin under 25 %.
- **Flights.** `mt07-m1` 36/36 rows, compare `mismatch=0 OK`; `mt07-m2` 64/64 rows, compare
  `mismatch=0 OK`; `mt07-margins-l1` and `-l2` 20 of 20 seeds pass every check and the pair
  `motor.log` is equal; graded rows in `docs/MEASUREMENTS.md` (mt07 section): starters 2/16
  and 2/30 (`host-tests` only), references pass, never_sleeps FAIL not VOID under half the
  plan at both levels (`run-completes,idle`, 3 points).

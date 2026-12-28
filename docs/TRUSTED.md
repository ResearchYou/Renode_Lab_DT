# SteadyCut trusted model, tools, host suite and references (steps 1 to 3)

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
| `trusted/tools/run_cluster.sh`, `stage.sh` | pod build/fly; stages references, alternatives, wrong patches and plans |
| `firmware/tests/run.sh`, `test_pure.c` | the host suite: 16 cases at level 1, 23 at level 2 (16+7); no case pins a free choice of D6 |
| `reference/firmware-l1/`, `-l2/` | the references in the student's two files (`sc_pure.c`, `steadycut.c`) |
| `reference/alternatives-l<N>/<name>/` | accepted alternatives as full sets of the student's files |
| `trusted/smoke/wrong/l<N>/*.patch` | wrong firmware patches on the level's reference |
| `tests/data/l1s1-plain.*` | committed excerpt of a flown log and its plan |

## The host model's changes from the hub (D1 to D3)

- `LAT_OC_US` 5 -> 1 (measured, mt03-q3); `BOOT_US` 200 -> 64 (measured, mt03-q3).
- `TICK_US` 1000 -> 1000.27 (measured, mt03-plain-q2: fit of tick B lines
  1000.268/1000.271/1000.274 on l1s1/l1s2/l2s1; quoted lines in `docs/SPEC-DELTA-mt04.md`). The
  phase is `random.Random(seed * 7919 + level * 104729 + 12345).uniform(0, TICK_US)`, its own
  generator, so `draw` does not move; `simulate` accepts `phase_us` for the D4 table.
- `draw`: two `cmd 0` events 50 ms apart at both levels; level 2's drawn raise is the fixed shape
  `load 32`, `cmd 1700`, 200 ms later `cmd 4200` (D2).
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

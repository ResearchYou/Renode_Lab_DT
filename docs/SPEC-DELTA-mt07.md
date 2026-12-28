# SteadyCut build step 4, last half: what changed and what the reviewer should change in SPEC.md (mt07)

One file for the reviewer: D1 to D8 of the task brief as built and measured in mt07, the
measurements that differ from SPEC.md, the images of record and what is left for the
reviewer and the persona rounds. Nothing in the hub, the SPEC, a limit's number, a weight,
the motor's constants, `MotorPlant.cs`, a verdict of `evaluate`, a reference, an alternative
or a patch was changed. `.git-credentials` was not opened, printed or changed and is in no
image.

## Done in this task

- **D1.** Commit `b2f19fca` changes only `grade.CPU_BUDGET_S[2]`: 140.0 -> 155.0 processor s
  (level 1 stays 95.0). It is three times the costliest accepted firmware
  (`limit_every_200us`, 50.57 s: 3.07 times) and 6.88 times the reference's most on an image
  (22.515 s, mt05-proof-l2).
- **D2.** Commit `49da76fa`. `evaluate` now returns a fifth element per check: a reason sentence when a
  precondition besides the number failed, naming the condition and the virtual time. A
  failed check of `grade.py` prints that reason instead of the numeric phrase; a bare number
  inside its limit is no longer shown as the fault (mt06b Q5: the `stop` message now says
  the bridge was already off in the 100 ms before the stop command at 6.692 s, with the
  worst time and limit beside it). `stall-trip`, `hall-trip`, `restart`, `commutation`,
  `speed-band`, `overshoot`, `no-start`, `peak-current`, `over-current-time` and `idle` get
  the same treatment when their precondition fails. Verdicts and values are unchanged:
  `tests/test_motor_verdicts.py` compares the failed set of every wrong firmware and
  never_sleeps at seeds 1 to 20 with `tests/data/mt07-before.tsv` written from the old code
  (800 runs).
- **D3.** The two statements are written: `ide/problem/problem.md` (139 lines) and
  `levels/2/problem/problem.md` (146 lines). Each holds the story in at most five lines,
  what the student writes and must not change, the `sc.h` and `sc_pure.h` interface, every
  requirement of its level with the number and unit `evaluate` judges, the shape of the
  drawn plan, how to run the host suite and an evaluation, an annotated excerpt of real
  `motor.log` lines, how the graded result is ordered and read, the `idle` wording, the
  budget and what a stopped run means. Level 2 states that the Hall handler and the tick
  read the clock in two contexts and unsigned differences can wrap by a microsecond
  (decision 31). `tests/test_statements.py` checks every check name and reading order,
  every requirement number against `motor.py` constants (and `grade.CPU_BUDGET_S`), the
  worked examples against the model's functions, the log excerpt against the committed log,
  every numeric token against its source, no reference code line and no wrong firmware
  name, and the hint format.
- **D4.** `docs/hints-l1.md` (10 hints) and `docs/hints-l2.md` (11 hints), each `## Hint N`
  naming the check it helps with, from orientation to one requirement each, no reference
  code or gains. Copies were not made in the hub.
- **D5.** `docs/SCENARIO.md` and `docs/INSTRUCTOR.md`: what the scenario teaches, the levels,
  every check with weight, threshold, evidence source and whether the participant can write
  it, the budget and the ratio it leaves, cost of one evaluation, what the persona rounds
  were not yet asked, and the known limits (rows on a limit, rows no run can see,
  `antiwindup_duty_only` phase-dependent). `scenario.yaml`'s `estimated_minutes` stays
  "proposed, not measured".
- **D6.** `personas/pace.py`: level 1 141 typed lines (`sc_pure.c` 43 + `steadycut.c` 98),
  level 2 65 (`14 + 51`), both under 250.
- **D7.** Images of record from clean commit `9b1108e3` (`pytest` before the build:
  `114 passed in 596.13s`): `renode-lab/steadycut:mt07-l1`
  `sha256:fbf9cc2146820c90c4e413ad9ae265e2257d9f1264017313cea15f1c93e0116f` (27.1 s) and
  `renode-lab/steadycut:mt07-l2`
  `sha256:d11eeace7d50e620b2280dded7eeda9dd536856751ee7e9e8e31ad839e286df1` (338.4 s).
  `mt07-m1` (36/36) and `mt07-m2` (64/64) compare `mismatch=0 OK`; no EXPECTED line changed.
- **D8.** `docs/margins.json` written by `tests/margins.py` from the reference rows at seeds
  1 to 20 a level on the images of record (`mt07-margins-l1`, `-l2`: 20 of 20 seeds pass and
  the pair `motor.log` is equal). Smallest margins: level 1 `overshoot` 52.0 % (worst 3.84 %
  at seed 5), level 2 `peak-current` 33.8 % (worst 5.955 A at seed 14); no margin under 25 %.
- **Graded rows.** `mt07-graded-l1`/`-l2`: starters 2/16 and 2/30 (`host-tests` only);
  references pass (16/16 and 30/30); never_sleeps stops at 2.8 s of 7.875 s and 3.1 s of
  8.06 s at level 1 (95.063 and 95.145 processor s) and 5.0 s of 11.073 s and 4.6 s of
  10.997 s at level 2 (155.126 and 155.058 processor s): under half the plan, FAIL not VOID.

## What the reviewer should change in SPEC.md

1. **Budget (section 5 "Completion and the processor budget", section 8, decision 21/28).**
   Name level 2's budget as 155 s (decision 28) and level 1's as 95 s; the ratio level 2
   leaves is 3.07 times the costliest accepted firmware (`limit_every_200us`, 50.57 s) and
   6.88 times the reference's most (22.515 s). The never-sleeping row stops under half the
   plan at both levels (numbers in `docs/MEASUREMENTS.md`) and is a FAIL, not a VOID.
2. **Failed check text (section 5, decision 29).** `evaluate`'s checks carry a fifth reason
   element when a precondition fails; describe it there and replace the `stop` example of
   section 5 / decision 29 with the new sentence. No verdict or limit moved.
3. **Check table and points (section 5).** The table lacks `trusted-inputs` (weight 1),
   `run-completes` is listed at the bottom, and `idle` (weight 1, R17) is only in the
   scenario.yaml checks; level 1 scores 16 points and level 2 30 (14 and 28 in section 5's
   sentence). Add the two rows to the table and make the totals 16 / 30. The statements'
   reading order is the one in `docs/SCENARIO.md`: `build`, `host-tests`, `trusted-inputs`,
   `run-completes`, `idle`, `no-start`, `commutation`, `speed-band`, `stop`, then level 2's
   `stall-trip`, `hall-trip`, `restart`, `peak-current`, `over-current-time`, and
   `overshoot` last; the speed-band/restart exception is in the level 2 statement.
4. **Statement paths and statement examples (section 2, section 7).** The statements are
   `ide/problem/problem.md` and `levels/2/problem/problem.md`; the hints are
   `docs/hints-l1.md` and `docs/hints-l2.md` (not one `docs/hints.md`). The statements carry
   the commutation and rpm worked examples and level 2's stall examples, not the reference
   gains or limiter step of section 7's table; mark those as illustrations only.
5. **Rows no run can see (section 6, "Decisions bent").** `stall_underflow` is no longer
   host-only: the Hall handler's stamped time can be a microsecond after the tick's read and
   the row trips at once in a run (mt06-m2); its EXPECTED row has
   `always=host-tests,speed-band,stall-trip,stop`. `commutation_polled_1ms` at level 2 keeps
   the Hall handler's invalid-code trip (hall-trip and restart pass on the twin);
   `limit_ignored` and `limit_off_until_look` were rewritten in C (`14a04d11`) and their
   EXPECTED rows stand. `antiwindup_duty_only` stays `sometimes=overshoot` (decision 22).
6. **Typed lines (section 1, section 3).** The old estimates 165 / 76 and mt04's 139 / 65
   are superseded by 141 / 65 measured by `pace.py` at `14a04d11`; level 2 is over the 60
   floor, so no ramp was added.
7. **Known limits (section 6, section 9).** Record the rows on a limit (`bang_bang_law`,
   `limit_every_10ms_same_step`, `limit_on_the_line`), the rows no run can see
   (`speed_law_in_handler`; host-only `invalid_codes_driven`, `integrator_not_held`,
   `limit_of_one_sign`) and `antiwindup_duty_only`'s phase dependence as in
   `docs/SCENARIO.md`.
8. **Persona rounds.** None has run on SteadyCut; `scenario.yaml`'s `estimated_minutes` is
   proposed, not measured. Ask the first round: whether the requirement tables and worked
   examples suffice without the hints; which free design each persona picks and where the
   hints are too specific; whether `antiwindup_duty_only`-like overshoot is met; whether the
   level 2 Hall-clock sentence is noticed; whether the 2-hour and hackathon slots match the
   estimate.

## Left for the reviewer and the persona rounds

- The hub copies of `docs/hints-l1.md` / `docs/hints-l2.md` (D4 says the reviewer makes
  them), and adding SteadyCut to the hub's registry sources before `factory/bin/gate`
  judges it.
- The first persona round on `mt07-l1` / `mt07-l2` (gate item (g) was UNKNOWN before mt07).
- The open findings list is in `~/lab-reports/20261226/mt07.md`; nothing in the tree was
  changed for a limit, a reference, an alternative, a patch or the model's constants.
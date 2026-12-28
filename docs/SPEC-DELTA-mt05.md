# SteadyCut step 4, first half: what changed and what the reviewer should change in SPEC.md (mt05)

One file for the reviewer: D1 to D7 of the task brief as decided and measured in mt05, the
harness and what differs from TurnKeeper, the SPEC lines that must follow, and the open points.
Run ids are under `~/lab-runs/mt05/`. Nothing in the hub, the SPEC, a limit's number or the
motor's constants was changed.

## Decided (D1 to D7)

**D1. The stop pair (`trusted/model/motor.py`, `c43a782b`).** `draw` keeps the first stop at its
old time, removes the vacuous second stop 50 ms after it, and ends the plan's last running stretch
with a second stop `t2` at the first grid point congruent to `t1 + 50 ms` modulo 100 ms no earlier
than 1000 ms after the final nonzero command (the stretch is 1000 to 1100 ms, over the 700 ms
floor); the plan ends 50 ms after `t2`, when `stop`'s window has closed. No RNG call is added or
removed: the motor draw and every non-stop event are identical to mt04's for every seed 1..200
of both levels (checked against `0a268f69`'s `motor.py`), the first stop is identical, only the
vacuous second stop is gone and the final stop/window is added. The plan end moves by -50 to
+50 ms around mt04's end (mean 0: `t2 + 50 ms` with `t2` uniform on the 100 ms grid in
`[last + 1000, last + 1100)`); level 1 ends 7.72..8.16 s and level 2 10.87..11.28 s over seeds
1..100. `test_the_draw_guarantees` reads the plan text over 1000 seeds a level and requires every
stop to end a stretch (previous command nonzero, at least 700 ms earlier), exactly two stops,
their difference 50 ms mod 100 ms, and the end at least 50 ms after the last stop; least counts:
level 1 `{stops 2, raised 3, speeds 3, loads 3}`, level 2 `{stops 2, raised 3, speeds 4, loads 5,
jam 1, hall 1, restart_cmds 3, fixed_raise 1}`. All mt04 logs are superseded for plan-dependent
claims; the proof was flown again (Q1 below).

**D2. The level 2 fixed raise.** Four shapes S1..S4 (load 32; speeds 1700->4400, 1700->4600,
1400->4200, 1400->4600) were tried in the model over seeds 1..300 with the five tick phases
0, 200, 400, 600, 800 us (results in `docs/MEASUREMENTS.md`, pod `mt05-d2`). (Filled in below.)

**D3. `limit_on_the_line` on a limit (`c43a782b`).** Moved from `reference/alternatives-l2/` to
`trusted/smoke/on-a-limit/l2/limit_on_the_line/`; `motor.ON_A_LIMIT` now holds it beside
`limit_every_10ms_same_step` and `bang_bang_law`; the study prints all three under "on a limit".
The accepted level 2 alternatives are therefore six: `speed_from_count_10ms`, `feed_forward_law`,
`commutation_in_thread`, `limit_off_until_look`, `stall_by_current_and_speed` and
`limit_every_200us`.

**D4. Levels, starters and the participant surface (`57085534`).** Level 1's starter is the
harness firmware with the stubs of the student's two files (`firmware/src/sc_pure.c`,
`firmware/src/steadycut.c`); level 2's starter is level 1's reference (`reference/firmware-l1/src/`)
plus stubs of `sc_limit_step` and `sc_stalled` in `levels/2/firmware/`. Both build and their host
suite is red: level 1 3 of 16 cases pass, level 2 starter 19 of 23 (the four level 2 limiter/stall
cases fail). The participant surface holds the firmware tree (11 files: `CMakeLists.txt`,
`prj.conf`, `boards/stm32f4_disco.overlay`, `include/sc.h`, `include/sc_pure.h`, `src/main.c`,
`src/sc_io.c`, the two student files, `tests/run.sh`, `tests/test_pure.c`), the problem directory
(placeholder `problem.md`, 7 lines, statement written in a later step), `renode/README.md` and
the run command `/workspace/scripts/entrypoint.sh`. It holds no reference of its level or above
(level 2's starter is level 1's reference: allowed), no alternative, no wrong patch, no
`trusted/model/`, no `MotorPlant.cs` plan and no `.git-credentials`.

**D5. Checks and weights.** `scenario.yaml` lists `build`, `host-tests`, `trusted-inputs`,
`run-completes` and then `motor.ORDER`; title "SteadyCut: the drive of a spindle motor"; id
`stm32f4-steadycut`; `estimated_minutes` marked "proposed, not measured"; weights are SPEC
section 5 plus `idle` weight 1 and `trusted-inputs` weight 1: 16 points at level 1 and 30 at
level 2. `host-tests` is the host suite through `labkit.hostjudge`; a red suite fails it and ends
the run unless `SC_RUN_ANYWAY=1` (recorded in `results.run_info.matrix_only`). `trusted-inputs`
and the sandbox are as TurnKeeper's. `evidence_files` is `motor.log`; `baseline` is
`[build, trusted-inputs]` at both levels, measured by `mt05-l1-starter`, `mt05-l2-starter` (2/16
and 2/30, `host-tests` the only failed check, no run flown).

**D6. The budget.** Placeholders 115 s (level 1) and 140 s (level 2) in `grade.py` on the trial
images `mt05-l1` and `mt05-l2`, said in a comment. Fixed from Q1's processor seconds in a commit
that changes only that number; images rebuilt as `mt05b-l1`, `mt05b-l2`. (Filled in below.)
No memory limit is named.

**D7. The graded run's seed.** Drawn as TurnKeeper draws it (`secrets.randbelow(2**31-1)+1`),
`SC_SEED=<n>` fixes it; `results.run_info.seed` records it; `plan.txt` and `motor.log` are kept in
`/workspace/output`.

## What differs from TurnKeeper's harness, and why

- The student's pure functions are checked by `trusted/native/driver.c` + `suite.py` with
  `labkit.hostjudge` (16 cases level 1, 23 level 2, the SPEC's worked cases); the visible
  `firmware/tests/run.sh`/`test_pure.c` is the participant's runner. Level 2's starter passes the
  level 1 cases, so its red suite is 4 of 23 cases (not 23).
- `grade.py` writes and copies `motor.log` and `plan.txt`; `completion` trusts `motor.log`'s
  `STAMP` every 100 ms (`reached=False`: the plant is independent of the firmware) and the run is
  void unless `MOTOR_PLANT_FINISHED` is in `renode.log` and `judge.missing_trusted` is empty.
- `idle` is read from `LOAD` lines the tree model writes after each `STAMP` exactly as under
  D3 of mt04; the busy-processor budget rule (past half fails on `idle`) is TurnKeeper's F2.
- One machine only, so rule 12 does not apply; `gen_resc.py` sets
  `emulation SetGlobalSerialExecution true` anyway.
- The scenario image copies labkit 1.6.1 from the hub commit `6d1dacd9` (TurnKeeper's vendored
  copy), base `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.1`; two builds for
  `mt05-l1`/`mt05-l2` from commit `57085534` (clean), digests in `docs/MEASUREMENTS.md`.

## What the reviewer should change in SPEC.md

- Section 4 level 1/2 times: plans now end 50 ms after the last stop (level 1 about 7.7..8.2 s,
  level 2 about 10.9..11.3 s); the stop pair is two running stretches, not two adjacent stops.
- Section 5 check `stop`: two stops, each ending a running stretch; `stop`'s window is 50 ms
  after the last stop.
- Section 5 total points: 16 at level 1 and 30 at level 2 with `idle` and `trusted-inputs`
  weight 1; list `trusted-inputs` in the check table.
- Section 6 level 2 alternatives: `limit_on_the_line` is on a limit (not accepted); six accepted
  at level 2. `antiwindup_duty_only`'s row is `sometimes=overshoot` (D2 below).
- Section 8 build step 4: trial image tags `mt05-l1`/`mt05-l2` and budget image tags
  `mt05b-l1`/`mt05b-l2`; budgets 115 and 140 processor s (if unchanged by Q1).
- The statement/hints placeholders are not the statement; the statement and hints follow in a
  later step (mt07).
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

**D2. The level 2 fixed raise (`mt05-d2`, `mt05-aw`, wall 7141.03 s and 1110.39 s).** Four
shapes S1..S4 (load 32; speeds 1700->4400, 1700->4600, 1400->4200, 1400->4600) were tried in the
model over seeds 1..300 with the five tick phases 0, 200, 400, 600, 800 us: `antiwindup_duty_only`'s
least overshoot was **4.17 % (S1, seed 174 phase 800), 3.81 % (S2, seed 174 phase 400), 5.18 %
(S3, seed 174 phase 400), 3.21 % (S4, seed 174 phase 600)** — all below the 10.0 % line, so
**no shape is taken**. (The other two conditions held for all four: reference fails 0/1500 with
smallest margins 29.2 % peak-current 6.376 A (S1), 26.8 % 6.585 A (S2), 30.9 % 6.217 A (S3),
27.3 % 6.54 A (S4); each of the six accepted alternatives fails 0/1500.) The raise stays at
load 32, 1700 -> 4200 and `antiwindup_duty_only`'s row in mt06 is `sometimes=overshoot`. No
limit and no weight moved.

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

**D6. The budget.** Trial images `mt05-l1`/`mt05-l2` carried 115 and 140 processor seconds as
placeholders (said in the comment). Q1's 40 reference runs a level on the image measured the
emulator's processor seconds (labkit's `renode_cpu_seconds` in `results.json`): level 1 least
24.54, median 28.06, most **31.23** s; level 2 least 20.82, median 21.19, most **22.52** s
(`mt05-proof-l1`, `mt05-proof-l2`). Three times the most, rounded up to a multiple of 5: **95 s**
at level 1 (3 x 31.234 = 93.70) and **70 s** at level 2 (3 x 22.515 = 67.55). Commit `ed6d61c9`
changes only `CPU_BUDGET_S` in `trusted/tools/grade.py`; images rebuilt from that clean commit as
`mt05b-l1` (`sha256:8b2c899ae77260c93dec5b6432d9aa85f8af1f76d4932a842d27b4d7c9124161`, 25.0 s)
and `mt05b-l2` (`sha256:6dad884a143211b0377d54571790b386b80310afcadd33f5eb479c1980db3efe`,
222.9 s). No memory limit is named. (The mt04 proof's 37.76/45.48 processor s were measured by
`time` on a `renode` whose console spun on closed stdin; on the image the grader's Renode is
launched with `--plain` and stdin held open, about one CPU, hence the lower budget numbers.)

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
  at level 2. `antiwindup_duty_only`'s row is `sometimes=overshoot` (none of D2's four shapes
  reached the 10 % least overshoot).
- Section 8 build step 4: trial image tags `mt05-l1`/`mt05-l2` and budget image tags
  `mt05b-l1`/`mt05b-l2`; budgets **95** and **70** processor s (decision 19's "near 113 and
  136" came from mt04's console-spinning `time` measurement; on the image the emulator uses
  about 22 to 31 s, so three times the most is 95 and 70).
- The statement/hints placeholders are not the statement; the statement and hints follow in a
  later step (mt07).
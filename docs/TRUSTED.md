# RailLock: the trusted yard (build step 1)

One STM32F4 (`stm32f4_disco`), one C# model [`InterlockingPlant.cs`](../trusted/renode/InterlockingPlant.cs),
host model [`yard.py`](../trusted/model/yard.py) (a byte copy of the hub's; never changed here). The plan text
([`gen_plan.py`](../trusted/tools/gen_plan.py)) holds all that `yard.draw` drew; the model draws nothing.
[`judge.py`](../trusted/tools/judge.py) runs `yard.evaluate` on log and plan, and with `--row` prints the host
model's verdict and the first record at which the two logs differ.

## Board

| Signal | Where |
|---|---|
| outputs: P1 drive, P1 direction (1 reverse), P2 drive, P2 direction | PD0..PD3 |
| outputs: green SW, SE, M1, L1, M2, L2 (low is red) | PD4..PD9 |
| inputs: track circuits AW, T1, M, L, T2, AE (1 free) | PE0..PE5 |
| inputs: P1 normal, P1 reverse, P2 normal, P2 reverse | PE6..PE9 |
| desk: `OP` 0x00, `ROUTE` 0x04, `ANS_ST` 0x08, `REQ_ID` 0x0C, `LOCKS` 0x10, `ANS_N` 0x14 | 0x50000000 |

The model writes `OP` (0 once the request is answered), `ROUTE` and `REQ_ID`; a firmware write to one of them is
logged as `BADWRITE` and ignored, and a register never answers a request by itself. The inputs are driven from
time 0, before the processor runs. A write to `ANS_ST` answers request `ANS_N` (`rl_answer` writes both).
[`rl.h`](../firmware/include/rl.h) is the whole board API; `main.c` calls `rl_start()` once and then `rl_scan()`
for ever, and the scan period or event design lives in the participant's `rl_scan`.

## Time

The model keeps one heap of events and one timer; times are whole microseconds, computed as `yard.py` computes
them, so equal firmware outputs give equal logs. An output edge or register access first calls the processor's
`SyncTime`, runs the events due by then, and is logged at that time. The point travel and train start delays
come from the plan's raw draw words, taken in the order the host model draws them.

## What a bench step waits for

A step is started by its delay after the step before it ended, or by an event of the yard plus its delay. A
fallback time, counted from the step before it ending, starts it if the event never comes (`yard.py`,
`arm_next`, `check_step_trigger`, `fire_fallback`).

| Step waits for | `yard.py` key | Used for |
|---|---|---|
| the front of train 1, 2 or 3 entering a section | `front:1:T1`, `front:1:M\|L`, `front:2:T2`, `front:3:M\|L` | requests under or behind a train |
| train 1 or 2 leaving the yard, train 3 leaving | `out:2`, `out:1`, `out:3` | next route, train 3's spawn, the last wait |
| a signal turning green | `sigon:<signal>` | conflicting request, cancel |
| train 1 stopping at a signal | `stop:1` | level 2 gain request |
| train 3 reaching the braking point | `brake:3:<signal>` | level 2 cancel past the braking point |
| the step before it (delay only) | `delay` | first requests, retries, cancel lock refusals |

A request step ends with the firmware's `accepted` or `refused` answer (a step that expects `failed` ends with the
`failed` answer, or 8 s after the request), and a request unanswered for 10 s is dropped; three in a row end the
bench (`GIVEUP`). A `spawn` step places a train, a `wait` step only waits. Plant events (`flicker`, `pdrop`) start
at their key plus delay, with their own fallbacks; a point fault starts 20 ms before its request and lasts 6.5 s from it (`PFAULT`; SPEC F8: a design that reads the desk
last would otherwise miss it by one look).
The bench ends when the last step does: `END` follows at the next 100 ms; nothing of the plan happens after the
bench ends. At 120 s the model logs `CAP` and ends.

## Log

`rail.log` lines are those of `yard.py` (SPEC section 2), `STAMP` every 100 ms by the model's own clock and `END`.
A run without a `MODEL` line, or without `END`, is no run (Renode exits 0 after a C# compile error). The console
line `SCANSTAT` (looks at `OP`, their spacing, input edge to look) is a measurement and not part of the log.

## Script (D4)

[`gen_resc.py`](../trusted/tools/gen_resc.py): `fsmcBank1`, `rom1`, `rom2` unregistered after the platform;
`macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"` after `LoadELF`; quantum
100 us, serial execution, advance immediately. A reset of the processor keeps the model's whole state and drives the
board's inputs again (the port's own reset may clear them); the board's output pins fall with the processor's reset.

## Running it

`stage.sh DIR` stages firmware, references, starters, tools, model and plans (seeds 1..3; with `--level N
--seeds A-B` those plans instead); in the pod `run_cluster.sh "label:level:seed:limit_s:variant:defs"` builds and
flies each (`variant`: `stub` or `smoke`; `ref1`, `ref2`, `start1`, `start2`, see [`REFERENCE.md`](REFERENCE.md)).
The smoke (`trusted/smoke/smoke/`) is the host model's reference policy in C with one `-D` switch per wrong row.

## Flown

Every row is the smoke with one switch. `rl04-p3` and `p5` flew eight rows a level at seeds 1 to 3 against the first `yard.py`,
`rl04-p6` (level 1) and `rl04-p7` (level 2) fly the one of this tree at seed 1:

| Level | Row | Failed checks, twin and host model alike |
|---|---|---|
| 1, 2 | reference (twice, equal to the byte), `stated_times`, `answer_last`, `look95_desk_first` | none |
| 1 | the stubs (`silent`) | answers points aspect lock release grant safety |
| 1 | `green_before_detection` | answers aspect release safety |
| 1 | `no_point_stop` | points |
| 1 | `no_route_lock` | answers lock safety |
| 1 | `ignores_occupied` | answers aspect lock grant safety |
| 1 | `no_point_timeout` | answers |
| 2 | the stubs (`silent`) | answers points aspect lock release debounce cancel grant safety |
| 2 | `no_debounce`, `release_without_next` | answers points lock debounce grant safety |
| 2 | `release_whole_l2` | answers release cancel grant safety |
| 2 | `cancel_immediate` | answers lock release cancel safety |
| 2 | `green_on_point_loss` | aspect |

In 21 of these 22 logs the records are the host model's in its order; `ignores_occupied` parts where a request due at the instant of
an answer is offered before the firmware's next write (`SPEC-DELTA-rl04.md`, 3). With the cap at 120 s no row runs into it at seed 1.

## Files of the host suite and the check table (build step 2, first half)

| File | What it is |
|---|---|
| [`trusted/native/driver.c`](../trusted/native/driver.c) | calls the participant's four pure functions and prints what they returned |
| [`trusted/native/suite.py`](../trusted/native/suite.py) | the grader's cases, expected values from `yard.py`, at most 12 report lines |
| [`trusted/tools/checks.py`](../trusted/tools/checks.py) | check ids, groups, weights (24 and 30) and the rows of a judged log; a check whose situation never came up is `not_shown` beside a failure (labkit 1.14.0) |
| [`firmware/tests/run.sh`](../firmware/tests/run.sh), [`test_pure.c`](../firmware/tests/test_pure.c) | the participant's sample suite, 24 known answers |
| [`tests/data/pure/`](../tests/data/pure) | five accepted designs and sixteen wrong ones, one change each |
| [`reference/`](../reference), [`levels/`](../levels) | references and starters of both levels ([`REFERENCE.md`](REFERENCE.md)) |
| [`trusted/tools/typed_lines.py`](../trusted/tools/typed_lines.py), [`flown_margins.py`](../trusted/tools/flown_margins.py) | typed-line count; margins of flown runs |
| [`trusted/tools/grade.py`](../trusted/tools/grade.py) | the grader: one graded run, exit 0 pass, 1 fail, 3 void; `stage.sh` also stages `trusted/given/` |
| [`tests/`](../tests) | grader, designs, cases, interface, check table, 1000 plans a level, cut logs |

The host suite judges the four functions by what they return, through `labkit.hostjudge`: expected values never reach
the process that runs the participant's code. Judged are routes 1..8 (`rl_aspect` also route 0, red), points P1 and P2,
masks of the six sections and detection pairs (0,0), (1,0), (0,1); `rl_conflict`, `rl_admits` and `rl_aspect` say yes
with any nonzero value, `rl_points_need` returns 0, 1 or 2 exactly. Both bits of a point at 1 are not judged. All cases
are enumerated but 200 of `rl_aspect`, drawn anew in every run. The tests need `labkit` from the hub and the host's `cc`:
`python -m pytest tests`.

## The grader (build step 2, second half)

[`grade.py`](../trusted/tools/grade.py) takes three files of the participant (`src/rl_pure.c`, `src/rl_pure.h`,
`src/raillock.c`), builds them over `given/` as another user, runs the host suite there, compares the trusted files,
then draws the seed and runs Renode with pace marks (16 slices of 7.625 s over the 122 s of the script, busy limit 0.6).
`labkit.completion` judges the ending before the yard's log is read; `run-completes` is one row, with the yard's reason
(the 120 s cap) when it has one. Without an `END` line a run is measured against the time at which the host model's
reference ends the same draw. The processor budget is 140 s at level 1 and 150 s at level 2, three times the dearest
accepted design, and the wall limit is three times the budget ([MEASUREMENTS.md](MEASUREMENTS.md)).
Environment variables are listed in the file's head.
Flown in `rl06-a` to `rl06-d`; at seed 1 the reference's `rail.log` and plan are byte for byte those of `tests/data`.

## The images (build step 4, first half)

[`docker/Dockerfile`](../docker/Dockerfile) builds one image a level (`--build-arg LEVEL=1` or `2`) on the lab base
with kit 1.15.0. `harness/` (tools, model, host suite, the yard's C#, `given/` = `firmware/` without the three
participant files and `tests/`) is root's and closed to other users. The yard is compiled once in the build. The IDE
image ([`docker/Dockerfile.ide`](../docker/Dockerfile.ide), [`docker-compose.yml`](../docker-compose.yml)) holds the
level's starter and statement. The manifest is [`scenario.yaml`](../scenario.yaml), the participant's notes are
[`renode/README.md`](../renode/README.md). The statements are
[level 1](../ide/problem/problem.md) and [level 2](../levels/2/problem/problem.md), their sources
[`STATEMENT-SOURCES.md`](STATEMENT-SOURCES.md). Hints are the next build step.

## Instructor notes and the pack

[`INSTRUCTOR.md`](INSTRUCTOR.md) says what the scenario grades, which checks every wrong program fails, how to run a row, the
budgets and the busy limit, and what makes a run void. The rows are patches in [`trusted/mutations/`](../trusted/mutations/);
their `EXPECTED` is written by [`expected_rows.py`](../trusted/tools/expected_rows.py).
[`tests/pack.py`](../tests/pack.py) writes the pack of a level, and [`tests/test_mutants.py`](../tests/test_mutants.py)
checks the patches, the names, the pack and the host suite of every row.

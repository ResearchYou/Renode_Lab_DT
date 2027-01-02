# UndaVerde: instructor notes

Three levels, each its own image (`--build-arg LAB_LEVEL=1|2|3`, tags `uv22-l1`, `uv22-l2`,
`uv22-l3`). A level's starter is the solution of the level below, so hand a level out after the
one below is solved.

| level | the student writes | runs x virtual s | processor budget a run | points | evaluation wall, reference | typed lines | hints |
|---|---|---|---:|---:|---:|---:|---|
| 1 | `seq.c`, `plan.c`, `control.c` | 1 x 60 | 230 s | 18 | 150 to 212 s | 157 | [hints-l1](hints-l1.md) |
| 2 | and `frame.c` | 1 x 65 | 315 s | 34 | 162 to 277 s | 172 | [hints-l2](hints-l2.md) |
| 3 | the same, and `plan_decode` | 1 x 90 | 425 s | 39 | 222 to 362 s | 86 | [hints-l3](hints-l3.md) |

## When an evaluation fails for time, and when it is void

- `run-completes` **failed**, "stopped at N s of M: ... kept the processor of cX busy ... %, the limit is 60 %": the
  busy limit (below). It is the participant's to fix (a loop that polls without sleeping); a second try fails the same way.
- `run-completes` **failed**, "used N s of processor time and had reached N of M virtual seconds; firmware that never
  sleeps...": the processor budget ended the run before the first tenth of the plan, so no share was ever read. A
  `k_yield()` loop does this. Also the participant's to fix.
- `run-completes` **failed**, "Until N s the firmware slept between its events. From there on..." or "until N s it had used
  N s of processor time, then...": the processor budget ended a run whose firmware stopped sleeping at N s (a polling or
  yielding loop) or reset itself without end from there on. The student looks at what happens at that moment.
- **Void**, "used N s of processor time, its limit... The busy limit had not stopped the run": the budget was used up
  although the shares read so far were under the limit and half of the plan or more was reached. A busy grading machine
  does that. Run it again. If a student reports it **twice**, run the reference on the same machine at the same time.
  If the reference is judged and the student's run voids again, their firmware keeps the processor busy somewhere,
  most likely from a moment in the last third of the run on: such a loop uses less than half of the budget, which the
  kit does not count against it. Tell them to look for it. If the reference voids too, the platform is too slow: report it to whoever runs it. A void is
  never a pass and costs the student no score.
- **Void** for other reasons (a wall limit, no time left after a slow build, a crash, an incomplete
  trusted log): nothing is the participant's doing. Run it again; if it voids twice, keep
  `results.json` and the logs and report it.

## The busy limit (from uv19, labkit 1.9.0)

The run is cut into ten slices; after each but the last the script notes how many instructions every controller has
executed. A run is stopped when a controller has been busy more than **60 %** of the virtual time so far
(`BUSY_LIMIT` in [grade.py](../trusted/tools/grade.py)). Measured on `uv19-l1`, `-l2`, `-l3` (highest of the four
controllers; reference over seeds 1 to 4, the others at seed 1):

| level | reference, highest | polls every 100 us of sleep | `spin` | stopped at | Renode wall, reference (s) | Renode wall, `spin` (s) | CPU, reference (s) |
|---|---:|---:|---:|---|---:|---:|---:|
| 1 | 1.28 % | 1.35 % | 100 % | 6.0 of 60 s | 153 to 156 | 80 | 148 to 152 |
| 2 | 1.47 % | 1.55 % | 100 % | 6.5 of 65 s | 149 to 160 | 82 | 144 to 155 |
| 3 | 1.48 % | 1.55 % | 100 % | 9.0 of 90 s | 181 to 202 | 90 | 179 to 199 |

The limit is 40 times the highest reference. "Polls every 100 us" is the reference with
`while (uv_now_ms() < now) { k_usleep(100); }` in place of its sleep: it passes every check at every level. The same
loop with `k_yield()` never sleeps and is emulated so slowly that it reaches no mark: 1.1, 1.5 and 1.5 virtual seconds
after 230, 315 and 425 s of processor time (at level 1 it fails; `uv19b-l1`). The reference's lamp, input, bus, centre,
tick, console and plan files at seeds 1 and 2 are byte for byte those of `uv18`; `renode.log` differs in the temporary
path and the end marker's random word.

## Accepted, though not what the reference does

- A level 2 or 3 firmware that **sets** its clock to every SYNC (steps under 1 ms) instead of
  correcting its rate. No check can see the difference: the cycle changes by less than 6 ms and the
  offsets hold. The statement asks for those two things (R9), not for the method.
- A firmware set to either end of a stated range: rows `ranges_low` (start-up flash 1000 ms, all
  red 300 ms, fail-safe flash with a 50 ms period) and `ranges_high` (2500, 800 and 200 ms) must
  pass at every level. The bench allows 5 ms beyond each end, for a clock up to 300 ppm off and a
  loop of 1 ms. The flash after RESET is counted from RESET. `ranges_low` also cuts a green at
  exactly 1000 ms (R4); 995 ms are accepted from uv21 on, for the same two reasons.
- Controllers that are off the grid within R9's 5 ms, in opposite directions: row `grid_edge`
  (controller 0 starts 3 ms early, the others 3 ms late) must pass at levels 2 and 3. R10 promises
  the green wave to whoever keeps R9, so the band may begin up to 8 ms after the platoon: twice
  the 5 ms of R9 less the 2 ms lead in the offsets. The row's band begins 3.7 to 4.4 ms after it. Until uv20 the limit was 0 ms, and a firmware
  that kept every rule could fail `green-wave` by tenths of a millisecond.

## Level 2: the mutants a grader catches (image `uv22-l2`, seeds 1 and 2; the seconds are uv15's)

Each is a patch on the level's reference ([EXPECTED](../trusted/mutations/EXPECTED)), and each
fails a run check at both seeds.

| mutant | failing checks, seed 1 | seed 2 | s (1 / 2) |
|---|---|---|---|
| `offset_wrong_sign` | `corridor-offset`, `green-wave`, `holdover-silence` | the same | 140 / 130 |
| `offset_wrong_node` | `corridor-offset`, `green-wave`, `holdover-silence` | the same | 133 / 129 |
| `clock_jump` | `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence` | the same | 131 / 129 |
| `drift_not_corrected` | `corridor-offset`, `holdover-silence` | `corridor-offset`, `green-wave`, `holdover-silence` | 130 / 129 |
| `slew_too_fast` | `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence` | `corridor-offset`, `slew-limit`, `holdover-silence` | 139 / 142 |
| `bad_crc_accepted` | `host-tests`, `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `slew-limit`, `green-wave`, `holdover-silence` | `host-tests`, `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter` | 129 / 130 |
| `foreign_node_accepted` | `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `slew-limit`, `green-wave`, `holdover-silence` | `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `green-wave` | 130 / 129 |
| `flash_on_silence` | `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `slew-limit`, `green-wave`, `holdover-silence` | `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `green-wave`, `holdover-silence` | 131 / 129 |
| `no_flash_lamp_fault` | `fail-safe-flash` | the same | 130 / 130 |
| `leave_flash_without_reset` | `fail-safe-flash` | the same | 130 / 131 |
| `flash_rate_wrong` | `fail-safe-flash` | the same | 132 / 129 |
| `ped_not_dark_flash` | `conflict-free`, `no-dark`, `fail-safe-flash` | the same | 141 / 138 |
| `fault_yellow_steady` | `fail-safe-flash` | the same | 131 / 128 |
| `tick_changed` | `run-completes`, `phase-order`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `fail-safe-flash` | `run-completes`, `phase-order`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter`, `corridor-offset`, `green-wave`, `holdover-silence`, `fail-safe-flash` | 85 / 85 |
| `spin` | `run-completes` | the same | 108 / 110 (`uv20`) |
| `poll_yield` | `run-completes` | the same | 354 / 354 (`uv20`) |

`tick_changed` no longer fails `startup-sequence` here: its start-up flash of 2501 ms is inside the 5 ms the bench allows
beyond a range since `uv17`. At level 1 the same flash lasts 2999 ms.

## Level 3: the mutants a grader catches (image `uv22-l3`, seeds 1 and 2; the seconds are uv15's)

Each is a patch on the level's reference ([EXPECTED](../trusted/mutations/EXPECTED)), and each
fails a run check at both seeds.

| mutant | failing checks, seed 1 | seed 2 | s (1 / 2) |
|---|---|---|---|
| `plan_change_mid_green` | `corridor-offset`, `slew-limit`, `holdover-silence`, `plan-change` | `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `plan-change` | 183 / 168 |
| `preempt_cuts_ped` | `min-green`, `pedestrian`, `preemption` | `min-green`, `pedestrian` | 185 / 168 |
| `preempt_never_released` | `pedestrian`, `bus-filter`, `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `plan-change`, `preemption` | the same | 186 / 167 |
| `preempt_wrong_direction` | `preemption` | the same | 182 / 171 |
| `plan_offsets_rotated` | `host-tests`, `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `plan-change` | the same | 185 / 169 |
| `spin` | `run-completes` | the same | 147 / 149 (`uv20`) |
| `poll_yield` | `run-completes` | the same | 469 / 469 (`uv20`) |

The untouched starter, graded, scores 2 of 34 and 2 of 39: its host suite is red, on the CRC and
the parser at level 2 and on `plan_decode` at level 3. That is the declared baseline. Run anyway
(matrix use), it fails `host-tests`, `corridor-offset`, `green-wave`, `holdover-silence` and
`fail-safe-flash` at level 2; and `host-tests`, `cycle-split`, `corridor-offset`, `slew-limit`,
`green-wave`, `holdover-silence`, `plan-change` and `preemption` at level 3. A level 1 solution
passes `bus-filter` and `slew-limit` at level 2 (it ignores the bus and keeps a steady cycle).

`clock_jump` is caught because its step goes away from the grid and grows; a firmware that only
sets its clock to each SYNC is accepted (above).

## Level 2: margins of the reference

20 seeds, 1..10 and 50001..50010, through `uv22-l2` ([margins.json](margins.json)).

| check | quantity | limit | reference worst | draw | margin |
|---|---|---|---:|---|---:|
| `startup-sequence` | flashing begins after boot | <= 500 ms | 0.452 | seed 50005 | 99.9% |
| `startup-sequence` | shortest start-up flashing | >= 1000 ms | 1499.792 | seed 2 | 50.0% |
| `startup-sequence` | longest start-up flashing | <= 2500 ms | 1500.4 | seed 1 | 40.0% |
| `startup-sequence` | shortest start-up all red | >= 300 ms | 820.0 | seed 50009 | 173.3% |
| `phase-order` | yellow off 300 ms | <= 15 ms | 1.2 | seed 2 | 92.0% |
| `phase-order` | all red off 100 ms | <= 10 ms | 0.985 | seed 2 | 90.1% |
| `min-green` | shortest vehicle green | >= 1000 ms | 1593.2 | seed 7 | 59.3% |
| `cycle-split` | MAIN green off the plan | <= 30 ms | 1.0 | seed 5 | 96.7% |
| `cycle-split` | cycle off the plan | <= 20 ms | 1.4 | seed 8 | 93.0% |
| `pedestrian` | walk after its press, in plan cycles | <= 1 cycles | 0.527 | seed 3 | 47.3% |
| `pedestrian` | steady walk off 300 ms | <= 15 ms | 1.2 | seed 1 | 92.0% |
| `pedestrian` | clearance off ceil(width/12) | <= 10 ms | 1.2 | seed 50005 | 88.0% |
| `corridor-offset` | MAIN green off its offset in corridor time | <= 5 ms | 1.6 | seed 3 | 68.0% |
| `slew-limit` | cycle length change from one cycle to the next | <= 6 ms | 2.0 | seed 4 | 66.7% |
| `green-wave` | narrowest band over MAIN green | >= 0.75 ratio | 0.999 | seed 7 | 33.2% |
| `green-wave` | green band begins after the platoon | <= 8 ms | -1.081 | seed 10 | 113.5% |
| `holdover-silence` | MAIN green off its offset in the silence | <= 5 ms | 1.4 | seed 8 | 72.0% |
| `fail-safe-flash` | flashing after the lamp fault | <= 200 ms | 1.002 | seed 50008 | 99.5% |
| `fail-safe-flash` | flash period outside its window | <= 200 ms | 0.0 | seed 1 | 100.0% |

## Level 3: margins of the reference

20 seeds, 1..10 and 50001..50010, through `uv22-l3` ([margins.json](margins.json)).

| check | quantity | limit | reference worst | draw | margin |
|---|---|---|---:|---|---:|
| `startup-sequence` | flashing begins after boot | <= 500 ms | 0.453 | seed 3 | 99.9% |
| `startup-sequence` | shortest start-up flashing | >= 1000 ms | 1499.79 | seed 2 | 50.0% |
| `startup-sequence` | longest start-up flashing | <= 2500 ms | 1500.4 | seed 1 | 40.0% |
| `startup-sequence` | shortest start-up all red | >= 300 ms | 820.0 | seed 50009 | 173.3% |
| `phase-order` | yellow off 300 ms | <= 15 ms | 1.2 | seed 2 | 92.0% |
| `phase-order` | all red off 100 ms | <= 10 ms | 1.2 | seed 1 | 88.0% |
| `min-green` | shortest vehicle green | >= 1000 ms | 1299.2 | seed 8 | 29.9% |
| `cycle-split` | MAIN green off the plan | <= 30 ms | 1.0 | seed 4 | 96.7% |
| `cycle-split` | cycle off the plan | <= 20 ms | 1.2 | seed 50004 | 94.0% |
| `pedestrian` | walk after its press, in plan cycles | <= 1 cycles | 0.511 | seed 50010 | 48.9% |
| `pedestrian` | steady walk off 300 ms | <= 15 ms | 1.2 | seed 2 | 92.0% |
| `pedestrian` | clearance off ceil(width/12) | <= 10 ms | 1.2 | seed 50005 | 88.0% |
| `corridor-offset` | MAIN green off its offset in corridor time | <= 5 ms | 1.6 | seed 50005 | 68.0% |
| `slew-limit` | cycle length change from one cycle to the next | <= 6 ms | 2.4 | seed 50004 | 60.0% |
| `green-wave` | narrowest band over MAIN green | >= 0.75 ratio | 0.999 | seed 50005 | 33.2% |
| `green-wave` | green band begins after the platoon | <= 8 ms | -1.266 | seed 50006 | 115.8% |
| `holdover-silence` | MAIN green off its offset in the silence | <= 5 ms | 1.2 | seed 5 | 76.0% |
| `fail-safe-flash` | flashing after the lamp fault | <= 200 ms | 1.0 | seed 6 | 99.5% |
| `fail-safe-flash` | flash period outside its window | <= 200 ms | 0.0 | seed 1 | 100.0% |
| `plan-change` | new plan, in the two cycles allowed | <= 1 ratio | 0.574 | seed 50005 | 42.6% |
| `preemption` | commanded green after PREEMPT | <= 2500 ms | 1634.8 | seed 6 | 34.6% |
| `preemption` | back in the wave, in the two cycles allowed | <= 1 ratio | 0.524 | seed 9 | 47.6% |

# Level 1

## Run it
The participant writes `src/seq.c`, `src/plan.c` and `src/control.c`. `tests/run.sh` checks the
pure functions on the host. Run builds the three files into the harness's firmware and flies one
random seed. `UV_SEED=N` flies that seed; `UV_RUN_ANYWAY=1` keeps going after a red host suite
(matrix use only). The grader is [trusted/tools/grade.py](../trusted/tools/grade.py); what it
trusts is in [TRUSTED.md](TRUSTED.md), cost in [MEASUREMENTS.md](MEASUREMENTS.md).

## Reading a result
- Every failed check names the seed, the controller, the measured value and the limit.
- A red host suite ends the run before Renode: the run checks read "not run".
- A firmware event that never happened fails its check. A missing trusted log voids the run.
- `SysTick ... written` in run-completes means student code wrote a SysTick register.

## On-target mutants (uv16)
One `*_on_target` patch per level holds a fault under `#ifdef __arm__` (level 1 a green pedestrian lamp beside MAIN
green, level 2 an accepted bad CRC, level 3 rotated plan offsets): the host suite compiles the right code and passes,
and the run checks fail as for the unguarded sibling, at both seeds ([MEASUREMENTS.md](MEASUREMENTS.md)).

## Scoring and baseline
18 points in 11 checks. The untouched starter, graded, scores 2: `build` and `trusted-inputs`,
which is the declared baseline. With `UV_RUN_ANYWAY=1` it also passes `run-completes`, and every
other run check fails.

## Proven mutants (image `uv22-l1`, seeds 1 and 2)
25 patches on the reference ([EXPECTED](../trusted/mutations/EXPECTED)); each fails a run check at
both seeds (the 21st is the on-target one below). The flown table is in [MEASUREMENTS.md](MEASUREMENTS.md). Five change only the control
loop (`overlap_one_tick`, `bounce_counted`, `request_in_clearance_lost`, `startup_skipped`,
`startup_no_allred`), as do the tick, spin and configuration block ones: their host suite is green.

`tick_changed` costs more than run-completes: doubling the tick period doubles every time the
firmware measures. `tick_restored` changes the tick for one millisecond and only the watch sees it.

## Where participants get stuck
The ordered hints are in [hints-l1.md](hints-l1.md). Frequent ones to expect: not debouncing the
button, a clearance computed from the wrong width, and a loop that never re-reads the clock.
Six persona sessions a level ran on `uv15` (28 December): all 18 passed within the budget without a hint. At level 1 nobody passed
the first run, at levels 2 and 3 three of six did.

## Margins of the reference
[margins.json](margins.json), written by `tests/margins.py` from the image's reference runs.
20 seeds, 1..10 and 50001..50010, through `uv22-l1`. Every worst value and its draw are those of `uv21`, `uv20`, `uv18`, `uv17` and `uv15`.

| check | quantity | limit | reference worst | draw | margin |
|---|---|---|---:|---|---:|
| `startup-sequence` | flashing begins after boot | <= 500 ms | 0.448 | seed 7 | 99.9% |
| `startup-sequence` | shortest start-up flashing | >= 1000 ms | 1499.096 | seed 7 | 49.9% |
| `startup-sequence` | longest start-up flashing | <= 2500 ms | 1500.4 | seed 3 | 40.0% |
| `startup-sequence` | shortest start-up all red | >= 300 ms | 499.6 | seed 1 | 66.5% |
| `startup-sequence` | longest start-up all red | <= 800 ms | 500.4 | seed 5 | 37.5% |
| `phase-order` | yellow off 300 ms | <= 15 ms | 0.4 | seed 1 | 97.3% |
| `phase-order` | all red off 100 ms | <= 10 ms | 0.4 | seed 1 | 96.0% |
| `min-green` | shortest vehicle green | >= 1000 ms | 1593.2 | seed 7 | 59.3% |
| `cycle-split` | MAIN green off the plan | <= 30 ms | 1.0 | seed 50010 | 96.7% |
| `cycle-split` | cycle off the plan | <= 20 ms | 3.0 | seed 5 | 85.0% |
| `pedestrian` | walk after its press, in plan cycles | <= 1 cycles | 0.57 | seed 50010 | 43.0% |
| `pedestrian` | steady walk off 300 ms | <= 15 ms | 0.4 | seed 1 | 97.3% |
| `pedestrian` | clearance off ceil(width/12) | <= 10 ms | 0.6 | seed 5 | 94.0% |

## Open before release
- No attack firmware was flown except the never-sleeping loop graded as a participant is (`spin-graded`).
- No round with students. Persona rounds: 18 of 18 sessions passed on `uv20` (1 January); `uv22`'s statements answer what they asked and get rounds of their own.
- The IDE image was not built, so its Run button and quick check are untried.
- The busy limit reads the share since the start. A loop that begins later is told by the costs and shares of the slices
  (`renode_slice_cpu_<run>`, `renode_open_cpu_<run>`, `renode_slice_busy_<run>` in `results.run`) when it used at least half of
  the budget: from about half of the plan on, that is flown (`loop_late`, `reset_loop_late`); one that begins in the last third
  voids each time.
- The budgets of 230, 315 and 425 s are 1.4 to 1.5 times the most the reference took on `uv20` (166.8, 212.9 and 288.0 s, 20 seeds a
  level on a full cluster); the factory's rule is three times. Who never sleeps is stopped by the busy limit, so a larger budget would
  only cost time on a `k_yield()` loop: raise it if one reference run is ever void. Level 3's run has a wall limit of 600 s minus the time already used (637 s would be 1.5 times
  its budget).

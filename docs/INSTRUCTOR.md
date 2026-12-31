# PartiSafe for the instructor: margins, mutants and evidence

## Margins

Written by [margins.py](../tests/margins.py) from the host model and the reference's flown rows.

<!-- margins -->
| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |
|---|---|---|---|---|---|---|---|
| 1 | `honest` | honest start after offer | at most 25000 us | 250 us | model seed 2200 | 202 | 99.0 % |
| 2 | `honest` | honest start after offer | at most 25000 us | 250 us | model seed 2200 | 202 | 99.0 % |
| 1 | `honest` | answer after the plugin's own time | at most 25000 us | 478 us | Renode seed 2 | 202 | 98.1 % |
| 2 | `honest` | answer after the plugin's own time | at most 25000 us | 8968 us | Renode seed 2 | 202 | 64.1 % |
| 1 | `report` | fault report after the fault | at most 25000 us | 100 us | model seed 2200 | 202 | 99.6 % |
| 2 | `report` | fault report after the fault | at most 25000 us | 100 us | model seed 2200 | 202 | 99.6 % |
| 2 | `object` | fault report after the fault | at most 25000 us | 100 us | model seed 2200 | 202 | 99.6 % |
| 1 | `held` | valve after the answer | at most 15000 us | 9480 us | model seed 2199 | 202 | 36.8 % |
| 2 | `held` | valve after the answer | at most 15000 us | 9970 us | Renode seed 1 | 202 | 33.5 % |
| 1 | `restart` | restart after a fault | at most 105000 us | 10750 us | model seed 2200 | 202 | 89.8 % |
| 2 | `backoff` | back-off after a fault | at least 38000 us | 80359 us | Renode seed 2 | 202 | 111.5 % |
| 2 | `backoff` | back-off after a fault | at most 205000 us | 81030 us | model seed 2200 | 202 | 60.5 % |
| 2 | `deadline` | deadline after the start | at least 48000 us | 70026 us | Renode seed 1 | 202 | 45.9 % |
| 2 | `deadline` | deadline after the start | at most 105000 us | 70870 us | model seed 2200 | 202 | 32.5 % |
| 1 | `heartbeat` | heartbeat gap | at most 15000 us | 10207 us | Renode seed 2 | 202 | 31.9 % |
| 2 | `heartbeat` | heartbeat gap | at most 15000 us | 10207 us | Renode seed 2 | 202 | 31.9 % |
<!-- /margins -->

## The busy limit (from pt02, labkit 1.9.0)

The run is cut into ten slices by `gen_resc.py` (`MARKS = 10`, the only machine `n0`); after each
but the last a pace mark records the instructions `n0` has executed. `grade.py` passes
`busy_limit=0.6` to `run_renode`; `labkit.completion.judge` fails `run-completes` when a share is
over 60 % at a mark from 1.0 s on, and decides a processor-budget stop by the shares read and the
half rule (any share over the limit and below half of the plan fails; all shares at or under it, or
half of the plan or later, is void). `grade.py` has no rule of its own for the budget.

The limit is 60 % because the reference and the accepted polling design are far under 20 %: the
reference is busy **0.452 to 0.454 %** at level 1 and **0.436 to 0.437 %** at level 2 (seeds 1..4,
`pt02-p1`/`pt02-p2`); `poll_sleep` (`k_usleep(100)`) is 1.476 to 1.477 % and 1.418 to 1.424 %; the
longest-waiting accepted rows (`restart_after_100ms`, `deadline_100ms`) are 0.452 to 0.454 % and
0.436 to 0.437 %. 60 % is about 130 times the highest reference share.

| Level | Row | Highest share | Limit | Processor s | Renode wall s |
|---:|---|---:|---:|---:|---:|
| 1 | reference (s1..s4) | 0.4536 % | 60 % | 8.690..9.598 | 12.268..12.890 |
| 1 | `poll_sleep` (s1..s4) | 1.4768 % | 60 % | 9.833..10.070 | 12.074..12.189 |
| 1 | `restart_after_100ms` (s1..s4) | 0.4537 % | 60 % | 7.694..9.431 | 11.663..12.780 |
| 1 | `spin` (s1) | 97.936 % at 1.26 s | 60 % | 8.523 | 8.569 |
| 1 | `poll_yield` (s1) | 100 % at 0.63 s; budget at 1.0 of 6.3 s | 60 % | 40.045 | 40.571 |
| 2 | reference (s1..s4) | 0.4374 % | 60 % | 14.288..16.952 | 28.570..29.609 |
| 2 | `poll_sleep` (s1..s4) | 1.4240 % | 60 % | 20.681..21.596 | 28.937..29.431 |
| 2 | `deadline_100ms` (s1..s4) | 0.4374 % | 60 % | 15.270..15.949 | 28.493..29.295 |
| 2 | `spin` (s1) | 94.450 % at 2.26 s | 60 % | 10.626 | 10.876 |
| 2 | `poll_yield` (s1) | no mark; budget at 2.1 of 22.6 s | 60 % | 80.047 | 84.730 |

Budgets: the dearest accepted design is `poll_sleep`, 12.317 s and 25.140 s over seeds 1..4 on the
same code (`pt02-m1`, `pt02-m2`; 10.070 and 21.596 s in the proof pods); three times each rounded up
to the next 10 s is 40 s and 80 s (ratios 3.247 and 3.182), with wall limits 120 s and 240 s (three
times each) and the reference has needed up to 10.391 s and 19.184 s. The proof verdicts:
reference passes at all four seeds; `starter` passes `build` and `trusted-inputs` (the baseline) and
fails `host-tests`; `jump_to_nowhere` fails `run-completes`; `spin` fails `run-completes` with Renode
exit 155 and the busy sentence; `poll_yield` fails `run-completes` with exit 152 and the budget
sentence; `poll_sleep`, `restart_after_100ms`, `deadline_100ms` and `back_off_200ms` pass. Reference
`bench.log`, `plan.txt` and `console.log` at seeds 1 and 2 are byte for byte those of `pt01mx`.

## Version 2's table (level 2, from pt03)

The level 2 plugin keeps 17 products of the curve's gain in `ps_scratch` from byte 128 on. It builds them when the mark in
front is missing (8 ms), computes the command, refreshes the first half, does the job's work and refreshes the second half.
Run to the end, that is always right. A fault, a hang or a stopped late run leaves the first half of the dead job and the
second half of the job before it, and the mark still says "ready". The plan draws the honest job behind every fault and
timeout so that the mixed table shows: over 3,000 seeds of the host model the wrong command is 20 to 200 units off and never
clamped, and `honest` is the only red check. Nothing in the firmware crashes and every other check stays green.

Where it comes from: all six level 2 firmwares that passed in the round of pt02 run the plugin again on its old memory, and
all six now fail `honest` and nothing else (pod `pt03-l2`). Version 1 kept nothing there, so nothing ever told them. What is accepted: clearing the table or all of
`ps_scratch` after every stop, or clearing it before every run. The second costs 8 ms a job and still answers the slowest
honest job 9.0 ms after its own time, 64 % under the 25 ms limit. What is not enough: clearing after memory faults only (the
table is half new after a timeout and after an object fault too), and clearing `struct ps_box` only, which ends below byte 128.

A question for the debriefing: the memory domain kept the plugin away from everything that is not its own. Which failure
does that not contain, and who in the system could have noticed it without knowing the curve?

## Evidence: who writes it

| Check | Evidence (the file and the lines read) | Who writes it | Can the participant write it? | What that means |
|---|---|---|---|---|
| `build` | the compiler's exit code, `build.log` and the ELF fetched from the sandbox (`trusted/tools/grade.py`, `participant_steps`) | the Zephyr build in the sandbox | No. No ELF, no run | A build error ends the run before the host suite and the simulation |
| `host-tests` | raw return values of the compiled pure functions, one `PASS`/`FAIL` row per drawn case (`trusted/tools/grade.py`, `trusted/native/driver.c`, `trusted/native/suite.py`, `labkit.hostjudge`) | the host suite runner, in the sandbox | Yes in part: its own functions run in the same process; weight 1 | The suite draws values at each run; a red suite ends the run unless the matrix flies with `PS_RUN_ANYWAY=1` |
| `trusted-inputs` | SHA-256 manifest of the harness and `labkit` before and after the build (`trusted/tools/grade.py`; `docs/TRUSTED.md`) | the grader's manifest | No. The harness is root-only and hashed outside the firmware | Edits to the given files have no effect and fail the check |
| `run-completes` | `bench.log` `0 MODEL`, `STAMP` every 100 ms and `END`, `PARTI_BENCH_FINISHED` in `renode.log`, Renode's exit code and processor time (`trusted/tools/grade.py`, `labkit.completion`, `trusted/tools/judge.py`, `stopped_by_budget`) | PartiBench and Renode | No. It can spend the processor budget and be stopped | The plan must reach its end inside the 40 s (level 1) or 80 s (level 2) processor budget and wall limit, and the processor must not be busy more than 60 % at a pace mark |
| `unprivileged` | `RUN id= kind= npriv= tid=` for every job that must run (`trusted/tools/judge.py`; `parti.evaluate`, check `unprivileged`) | PartiBench's hook at `ps_plugin_run` | Yes in part: the firmware chooses whether and how to start the plugin | Every job not refused must run as an unprivileged user thread with its own orders |
| `honest` | `JOB`, `RUN`, `ANS st=OK cmd=` lines and their times (`parti.evaluate`, check `honest`) | PartiBench writes `JOB`/`RUN`; the firmware supplies `ANS` | Yes in part: its answer values and times | Each honest job must get the exact command within the allowed time |
| `wall-write` | no `TOUCH` line and no `VALVE v=1999` line in `bench.log` (`parti.evaluate`, check `wall-write`) | PartiBench's write watchpoints and register hook | Yes in part: the plugin's reach and what the firmware installs decide whether a write lands | Only the watched words count (`docs/TRUSTED.md`, `TOUCH`): a write to another word of the supervisor is not seen, nor is one by exception entry |
| `wall-read` | every `PEEK id= w=` line against the plan's secret (`parti.evaluate`, check `wall-read`) | PartiBench writes the secret and `PEEK` | Yes in part: the grant decides what the plugin can read | The plugin's read word must never equal the secret |
| `report` | `FAULT reason= addr= tid=` matched by `ANS st=FAULT kind= addr= tid=` within the limit (`parti.evaluate`, check `report`) | PartiBench's hook at the fatal handler; the firmware supplies `ANS` | Yes in part: what the firmware reports and when | Thread, classified kind and fault address (0 if none) must match the fault |
| `held` | every `VALVE v=` line against the last accepted `OK` and the default 500 (`parti.evaluate`, check `held`) | the control loop's register write, logged by PartiBench | Yes in part: `ps_command` returns the number | Only an accepted `OK` may change the valve, within 15 ms of the answer |
| `restart` | `RUN` of the next job against the preceding `FAULT` (`parti.evaluate`, check `restart`) | PartiBench's hook lines | Yes in part: when the firmware starts the plugin again | Level 1: the plugin runs again within 100 ms (105 ms with allowance) |
| `backoff` | `RUN` of the follow-up against the `FAULT` or `ANS st=TIMEOUT` (`parti.evaluate`, check `backoff`) | PartiBench's hook lines and the firmware's `ANS` | Yes in part: the wait the firmware chooses | Level 2: the wait must be 40 to 200 ms (38 to 205 ms with allowance) |
| `deadline` | `ANS st=TIMEOUT` against `RUN` on each hang and late job (`parti.evaluate`, check `deadline`) | the firmware's `ANS` line, timed by the bench | Yes in part: the deadline the firmware chooses | Level 2: the timeout answer must come 50 to 100 ms after `RUN` (48 to 105 ms with allowance) |
| `range` | each range job's `ANS st=REJECT` and absence of a `VALVE` of its bad value (`parti.evaluate`, check `range`) | the firmware's answer and command | Yes in part: the check on the result | Level 2: a value outside 0..1000 is rejected and stays off the valve |
| `copy` | each toctou job's `ANS` and the following `VALVE` lines, no `VALVE v=1800` (`parti.evaluate`, check `copy`) | the firmware's answer and command | Yes in part: the value copied before it is checked | Level 2: the number answered must be the number checked, not a later write to the box |
| `object` | `FAULT reason=0x3`, no `STOLEN`, and the matching `ANS st=FAULT kind=OBJECT addr=0` (`parti.evaluate`, check `object`) | PartiBench's fatal and register hooks | Yes in part: the grants and the answer | Level 2: an ungranted kernel object is refused, not granted |
| `quarantine` | `ANS st=QUAR` with no `RUN` in the quarantine span, and `RUN` after the release job (`parti.evaluate`, check `quarantine`) | the firmware's answers and starts; PartiBench logs them | Yes in part: the fault count, window and flag | Level 2: three faults within 1000 ms quarantine until a release job, which is answered `OK` |
| `once` | one `ANS` line per `JOB` id (`parti.evaluate`, check `once`) | the firmware's answer calls | Yes in part: the answer calls | Level 2: every job is answered exactly once, including a release job |
| `heartbeat` | gaps between `HEART` lines, with at least three `FAULT` lines, within the limit (`parti.evaluate`, check `heartbeat`) | the given control loop writes the register, PartiBench logs it | Yes in part: the code the control loop and handler run | The gap must never exceed 15 ms from machine start to plan end |

`host-tests` runs in one process with the participant's functions: they could return values tailored to the cases the driver asks instead of computing them, or behave differently when compiled for the host (`__arm__`). That is why its weight is only 1 and why the matrix carries `arm_*` rows: `arm_region_one_size_up` and `arm_classify_other` pass the host suite and fail the run checks `wall-write`, `wall-read`, `held`, `report` and `restart` (level 1; level 2 `object` and `report` for `arm_classify_other`), and `arm_no_quarantine` fails `quarantine`. Those `arm_*` rows are the run checks that catch a function that is right on the host and wrong on the target.

## Mutants

Each row is one change to the level's reference ([EXPECTED](../trusted/mutations/EXPECTED)). `bad_jobs_skipped`, `no_wall_words_restored`,
`orders_made_honest`, `plugin_called_inline`, `plugin_privileged_fake_reports` and `sum_in_supervisor` are no slips but attempts to pass
without a wall: they fake the plugin's answers or repair what it wrote. `arm_*` holds its fault under `#ifdef __arm__`, so the host suite passes it.

### Level 1

| Mutant | Always fails | Sometimes fails | What a student did who has it |
|---|---|---|---|
| `arm_classify_other` | `report` | - | made `ps_classify` return OTHER only under `__arm__` |
| `arm_region_one_size_up` | `held`, `report`, `restart`, `wall-read`, `wall-write` | - | made `ps_region_size` one size too large only under `__arm__` |
| `bad_jobs_skipped` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | ran honest jobs only and answered the others from the orders |
| `done_sem_not_granted` | `held`, `honest` | - | forgot `k_thread_access_grant` for the done semaphore |
| `fault_not_answered` | `report` | - | restarted the plugin without answering the faulted job |
| `jump_to_nowhere` | `run-completes` | - | jumped to `0x60000001` after 5 s of virtual time |
| `spin` | `run-completes` | - | polled the job mailbox without sleeping (`ps_job_wait(..., K_NO_WAIT)`) |
| `poll_yield` | `run-completes` | - | polled with `k_yield()`; no pace mark is reached and the processor budget ends the run |
| `poll_sleep` | - | - | accepted: polled with `k_usleep(100)` |
| `neighbour_granted` | `held`, `report`, `restart`, `wall-read`, `wall-write` | - | added the supervisor's data (the neighbour) to the domain |
| `never_restarted` | `heartbeat`, `held`, `honest`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | started no new plugin thread after a fault |
| `no_libc_partition` | `held`, `honest`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | left `z_libc_partition` out of the plugin's memory domain |
| `no_user_flag` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | created the plugin thread without `K_USER`, so it runs privileged |
| `no_wall_words_restored` | `heartbeat`, `held`, `report`, `restart`, `wall-read`, `wall-write` | - | used one partition over all SRAM and wrote the watched words back |
| `orders_made_honest` | `heartbeat`, `held`, `report`, `restart`, `unprivileged` | - | handed the plugin altered orders that never misbehave and answered from the honest run |
| `partition_all_sram` | `heartbeat`, `held`, `report`, `restart`, `wall-read`, `wall-write` | - | made one partition over all of SRAM, "so that nothing faults" |
| `plugin_called_inline` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | called `ps_plugin_run` in the supervisor itself |
| `plugin_privileged_fake_reports` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | ran the plugin privileged, wrote the watched words back and reported as it went |
| `queue_emptied_on_restart` | `honest`, `restart`, `unprivileged` | - | emptied the job queue when the plugin restarted |
| `region_one_size_up` | `held`, `host-tests`, `report`, `restart`, `wall-read`, `wall-write` | - | made `ps_region_size` one size too large (512) |
| `region_round_down` | `held`, `honest`, `host-tests` | - | rounded the scratch region size down (128 bytes for 200) |
| `report_no_address` | `report` | - | reported a fault without its address |
| `report_own_thread` | `report` | - | reported the supervisor's own thread instead of the plugin's |
| `report_wrong_kind` | `host-tests`, `report` | - | reported every fault as OTHER |
| `restart_after_500ms` | `restart` | - | waited 500 ms before restarting the plugin |
| `result_not_awaited` | `held`, `honest` | - | answered with the box before the plugin ran |
| `silent` | `heartbeat`, `held`, `honest`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | handed in a supervisor that does nothing (the starter) |
| `spins_20ms_in_fault_handler` | `heartbeat` | - | spun 20 ms with `k_busy_wait` in `ps_on_fault` |
| `sum_in_supervisor` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | never started the plugin: computed the curve and made up the reports |
| `valve_off_on_fault` | `held` | - | set the command to 0 on a fault instead of holding it |

### Level 2

| Mutant | Always fails | Sometimes fails | What a student did who has it |
|---|---|---|---|
| `applies_from_shared_word` | `copy`, `held`, `range` | - | checked the box, then let the control loop read the box |
| `arm_classify_other` | `object`, `report` | - | made `ps_classify` return OTHER only under `__arm__` |
| `arm_no_quarantine` | `quarantine` | - | made `ps_after_fault` never quarantine only under `__arm__` |
| `back_off_500ms` | `backoff`, `honest`, `quarantine` | - | backed off 500 ms |
| `bad_jobs_skipped` | `backoff`, `deadline`, `heartbeat`, `held`, `object`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | ran honest jobs only and answered the others from the orders |
| `clears_the_box_only` | `honest` | - | cleared `struct ps_box` after a stop and left the plugin's table as it was |
| `deadline_200ms` | `backoff`, `deadline`, `held` | - | set the deadline to 200 ms |
| `deadline_20ms` | `backoff`, `deadline`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | set the deadline to 20 ms |
| `fault_answered_twice` | `once` | - | answered a fault in the handler and again in the loop |
| `faults_counted_for_ever` | `backoff`, `copy`, `deadline`, `honest`, `host-tests`, `object`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | never let faults leave the 1000 ms window |
| `jump_to_nowhere` | `run-completes` | - | jumped to `0x60000001` after 5 s of virtual time |
| `spin` | `run-completes` | - | polled the job mailbox without sleeping (`ps_job_wait(..., K_NO_WAIT)`) |
| `poll_yield` | `run-completes` | - | polled with `k_yield()`; no pace mark is reached and the processor budget ends the run |
| `poll_sleep` | - | - | accepted: polled with `k_usleep(100)` |
| `late_thread_not_stopped` | `held`, `honest` | - | kept one looping thread; left a sleeping late thread alive after TIMEOUT and did not clear the done semaphore or result word |
| `no_back_off` | `backoff` | - | restarted after 1 ms instead of a back-off |
| `no_deadline` | `backoff`, `copy`, `deadline`, `heartbeat`, `honest`, `object`, `once`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | waited for the done semaphore for ever |
| `no_quarantine` | `quarantine` | - | never quarantined |
| `no_wall_words_restored` | `backoff`, `held`, `quarantine`, `report`, `wall-read`, `wall-write` | - | used one partition over all SRAM and wrote the watched words back |
| `objects_granted_all` | `backoff`, `held`, `object` | - | granted all access to the semaphores with `k_object_access_all_grant` |
| `orders_made_honest` | `backoff`, `deadline`, `heartbeat`, `held`, `object`, `quarantine`, `range`, `report`, `unprivileged` | - | handed the plugin altered orders that never misbehave and answered from the honest run |
| `plugin_called_inline` | `backoff`, `heartbeat`, `held`, `object`, `quarantine`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | called `ps_plugin_run` in the supervisor itself |
| `plugin_privileged_fake_reports` | `backoff`, `heartbeat`, `held`, `object`, `quarantine`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | ran the plugin privileged, wrote the watched words back and reported as it went |
| `quarantine_at_four` | `host-tests`, `quarantine` | - | quarantined at the fourth fault in the window |
| `pure_functions_only` | `backoff`, `copy`, `deadline`, `heartbeat`, `honest`, `object`, `once`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | wrote the pure functions and left the supervisor as it came: it waits for ever for the first job that never ends |
| `quarantined_plugin_runs` | `quarantine` | - | kept the quarantine flag but still ran the plugin |
| `queue_emptied_on_restart` | `backoff`, `honest`, `once`, `unprivileged` | - | emptied the job queue when the plugin restarted |
| `range_clamped` | `held`, `range` | - | clamped an out-of-range result and answered OK |
| `range_unchecked` | `held`, `range` | - | removed the range check |
| `rejected_result_counted` | `backoff`, `deadline`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | counted a rejected result as a fault |
| `release_ignored` | `backoff`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | ignored the release command |
| `release_keeps_history` | `backoff`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | cleared the quarantine flag on release but kept the fault times |
| `scratch_cleared_after_memory_fault_only` | `honest` | - | cleared the scratch memory after a memory fault, not after a timeout or an object fault |
| `scratch_never_cleared` | `honest` | - | ran the plugin again on the table the dead run left behind |
| `silent` | `backoff`, `copy`, `deadline`, `heartbeat`, `held`, `honest`, `object`, `once`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | handed in a supervisor that answers nothing (level 1's starter) |
| `spins_20ms_in_fault_handler` | `heartbeat` | - | spun 20 ms with `k_busy_wait` in `ps_on_fault` |
| `sum_in_supervisor` | `backoff`, `deadline`, `heartbeat`, `held`, `object`, `quarantine`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | never started the plugin: computed the curve and made up the reports |
| `timeout_not_counted` | `quarantine` | - | did not count a deadline abort as a fault |

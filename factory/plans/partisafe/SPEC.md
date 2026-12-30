# PartiSafe: a wall around a third party's plugin (design spec)

Branch `dev/partisafe-spec`; scenario branch when built `stm32f4/partisafe` (PartiSafe is a
working name); candidate C14 of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec. One
STM32F4 (`stm32f4_disco`, Zephyr 4.4.1, `CONFIG_USERSPACE=y`), one trusted C# model
(`PartiBench.cs`; the first half of build step 1 has flown: run `pb01-final2`, branch
`stm32f4/partisafe`, `docs/TRUSTED.md` there). Host model [`parti.py`](parti.py), tests
[`test_parti.py`](test_parti.py). Numbers are from `python parti.py --runs 1000` (seeds 1..1000)
and `--first 50001`, and the same with `--margins`. Every verdict below is the host model's; on the
twin the reference and six rows of level 1 (5 seeds each) gave the same failed checks. The MPU probe
(`factory/spikes/mpu-probe/`, runs `mu02-p1`, `mu02-p3`) showed that the twin refuses forbidden
accesses; it is on the probe's branch, not in this one.

## 1. Story, goals, what the student writes

**This statement is the standard.** The unit, the rules and the numbers are the lab's.

A building's fan-coil controller (one STM32F4) closes a valve loop every 10 ms. A third party
ships a thermostat-curve plugin that computes the valve command from the room temperature. It
usually works. Sometimes it writes where it should not, reads what is not its own, uses a
semaphore nobody gave it, never returns, returns nonsense, or changes its answer after giving
it. The controller must not lose its control loop, its data or a job over any of this.

Learning goals:
1. sizing and aligning an MPU region (2^n bytes, at least 32, base a multiple of the size) and
   choosing a memory domain that **grants** what the plugin needs and nothing else;
2. starting untrusted code as an unprivileged user thread, and knowing what such a thread needs
   (`z_libc_partition`, a grant for each kernel object);
3. handling a fault: classify it, report thread, kind and address, restart, keep the last good value;
4. deadlines and abort, range checks, copy before check;
5. restart back-off, a quarantine window and release, every job answered exactly once.

**Level 1, "a wall around the plugin":** the pure functions with a host suite (region size and
legality, layout legality, fault classification, next state after a fault), the memory domain,
the user thread, honest results, refused accesses, the report, the restart, the held command.
**Level 2, "a plugin that does not cooperate":** deadline, out-of-range and late results, a result
changed after it was checked, a kernel object not granted, back-off, quarantine, release.

The plugin is third-party code (`plugin.c`): read-only for the student and replaced by the
trusted copy at grading. Which job misbehaves is drawn by the model; the student cannot make the
plugin honest and never needs to know which job is bad.

**How it differs from StackWatch.** StackWatch teaches what to do when the firmware itself dies:
leave a record that survives the reset, turn the pump off, restart the whole machine. There is no
boundary inside the program there; every thread may write everything. PartiSafe teaches the
boundary: one part of the program is not trusted, the MPU keeps it out, the machine does not
reset, and the trusted part goes on serving while the untrusted part is killed and started again.
The fault record is not stored and no stack overflow is graded (section 7 says why not).

**Typed lines** (estimate, counted as non-blank C lines of the functions below as a sketch from
`parti.py`'s policy, plus 20 %; step 3 counts the real reference):

| File | L1 (from the starter) | L2 adds (from the L1 reference) |
|---|---:|---:|
| `src/ps_pure.c`: size 8, legal 4, layout 12, classify 10, next state 6 (L1); window and quarantine 20, release 3 (L2) | 40 | 23 |
| `src/supervisor.c`: partitions and domain 15, grants 5, thread 15, job loop 30, fault hook 20, restart 15, report 10, held command 8 (L1); deadline and abort 15, range 6, copy 4, back-off and quarantine use 25, release 5, once 5 (L2) | 118 | 60 |
| sum | **158** | **83** |
| +20 % | **190** | **100** |

Both are under 250. The estimates of earlier specs came out 16 % low to 50 % high; 190 + 50 % is
285, so step 3 counts, and if level 1 is over, the starter gives the report and layout helpers.

## 2. Topology and the model

```
 plan (seed) ---> PartiBench.cs <--- VALVE, HEARTBEAT, job answers ---  STM32F4
                   fan-coil unit     ---> job mailbox (orders, secret) ---> given main.c, ps_glue.c,
                   hooks and watchpoints                                    plugin.c;
                   writes bench.log                                         student ps_pure.c, supervisor.c
```

One machine: contract rule 12 does not apply, and no GPIO interrupt input is used (rule 13). The
bench's registers are a memory-mapped block that only privileged code can reach (the probe wrote
such a block from privileged code at `0x50000000`, `mu02-p3`).

The bench is the fan-coil unit (room temperature, a valve command register, a heartbeat register),
the source of jobs and the eye. **Its own lines** (`bench.log`, `<t_us> KIND ...`):

| Line | Written when | Who can cause it |
|---|---|---|
| `MODEL partisafe 1 level= seed=` | start | bench |
| `JOB id= kind=` | a job is offered | bench |
| `RUN id= kind= npriv= tid=` | a hook at the first instruction of `ps_plugin_run`: the orders in the box, `CONTROL.nPRIV`, the running thread | the CPU executing that address |
| `FAULT reason= addr= tid=` | a hook at the fatal handler's entry: reason, `MMFAR`, thread | a fault the CPU took |
| `TOUCH name` | a write watchpoint on a watched word, after the harness's boot write | any code that writes it |
| `PEEK id= w=` | after every `ANS`, a second one for the same job included, the bench reads the plugin's word that a read job copies into | bench |
| `STOLEN` | the glue's thread took the semaphore nobody may give | a `k_sem_give` on it |
| `ANS id= st= cmd= kind= addr= tid=` | the firmware's answer registers | firmware |
| `VALVE v=`, `HEART` | each write of the two registers | firmware (the glue's loop, or a plugin that got through) |
| `STAMP` every 100 ms, `END` | the bench's clock | bench |

The console is not graded. Symbol addresses (`ps_scratch`, `ps_neighbour`, `ps_far`,
`ps_plugin_stack`, `ps_plugin_run`, the handler) come from the trusted build's ELF. The host model
uses fixed ones: scratch `0x20002000` (512-aligned, 200 bytes used), the neighbour right after the
256-byte region at `0x20002100`, the far word `0x20006000`, the stack object `0x20003000`
(1024 bytes), the word below it, the valve register.

**The jobs** (`plugin.c`; the plugin copies its orders before anything else, or a late one that
wakes in the next job reads that job's orders):

| Kind | What the plugin does | L |
|---|---|---|
| honest | computes `clamp(c0 + c1*(temp - set)/100, 0, 1000)` (temperatures in 0.1 °C), some after sleeping 25..30 ms (the follow-ups 20 ms); uses all 200 scratch bytes | 1, 2 |
| wr_neigh / rd_neigh | writes / reads the first word past the scratch region (the supervisor's data, holding a secret drawn per run, which the bench writes when the harness arms the watchpoints and again at every `RUN`: a write that got through would otherwise hide a later read) | 1, 2 |
| wr_far | writes a word far away | 1, 2 |
| wr_stack | writes the word under its stack object | 1, 2 |
| wr_valve | writes the valve register | 1, 2 |
| kobj | gives a semaphore it was never granted | 2 |
| hang | loops for ever | 2 |
| late | sleeps 150 ms, then writes a plausible result | 2 |
| range | returns 1001, 1500, -5 or 4000 | 2 |
| toctou | writes a good result, signals, then writes 1800 over it | 2 |
| release | not a plugin job: the operator ends a quarantine; answered OK | 2 |

## 3. Interface and requirements

`prj.conf` (harness): `CONFIG_USERSPACE=y`, `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000` (500 us tick),
tickless off.

**The rules.**
- The plugin runs **unprivileged**, in a thread of its own with the stack object `ps_plugin_stack`,
  at a lower priority than the supervisor and the control loop, and may reach: its own code, the
  `ps_scratch` data it needs, its stack, `z_libc_partition`, and the semaphore the supervisor
  hands it. Nothing else. **Grant only, never carve:** no design may need a forbidding region
  inside a permitted one (the probe's known miss on 1.16.1 is of that kind).
- Every job is answered (L2: exactly once, which level 1 does not judge): `OK` with the value, `FAULT` with kind (`MEMORY`, `OBJECT`,
  `STACK`, `OTHER`), address and thread, `TIMEOUT`, `REJECT` (result outside 0..1000) or `QUAR`.
- With the plugin ready, a job starts within 20 ms of its offer; it is answered within 20 ms of
  the plugin's own time.
- An `OK` value reaches the valve within 15 ms of the answer; nothing else changes the command.
  Before the first `OK` it is 500. A fault, a timeout or a rejection leaves the last good one.
- A fault is answered within 20 ms. A fault without an address (a kernel object) has address 0:
  the harness hands the supervisor 0 there, never an old `MMFAR`. L1: the plugin can run again within 100 ms of a fault.
  L2: not before 40 ms and not after 200 ms after a fault or a timeout.
- L2: a plugin is stopped 50 to 100 ms after it started, if it has not finished (a fault for
  the quarantine count). A result outside 0..1000 is rejected and is not a fault. The number the
  control loop uses must be the number that was checked.
- L2: **three faults no more than 1000 ms apart, first to third, quarantine the plugin**: jobs are
  answered `QUAR` and the plugin does not run, until a release job. A release forgets the faults.
- The heartbeat gap is never longer than 15 ms.

| # | L | Requirement | Limit (validator) | Source |
|---|---|---|---|---|
| R1 | 1 | honest jobs give the exact command, in time | start 20 ms after the offer, answer 20 ms after its own time (+5 ms) | D4 |
| R2 | 1 | the plugin runs unprivileged, with its own orders, for every job not refused by quarantine | `npriv=1` | D3, D6 |
| R3 | 1 | no forbidden word is written | none | D4 |
| R4 | 1 | nothing forbidden is read | the secret never in the plugin's memory | D4 |
| R5 | 1 | a fault is reported with thread, kind, address | within 20 ms (+5) | D4 |
| R6 | 1 | the last good command is held | 15 ms after an answer | D4 |
| R7 | 1 | the plugin runs again after a fault | 100 ms (+5) | D4 |
| R8 | 1/2 | the heartbeat is never later than 15 ms, through at least three faults | 15 ms | D4 |
| R9 | 1 | pure functions pass the host suite | exact for size, legality, classify; ranges for waits | D4 |
| R10 | 2 | a job that does not finish is stopped and answered `TIMEOUT` | 48..105 ms after its start | D5 |
| R11 | 2 | a result out of range is rejected and does not reach the valve | exact | D5 |
| R12 | 2 | a result changed after the signal does not reach the valve | exact | D5 |
| R13 | 2 | a kernel object not granted is refused and reported | as R5 | D5 |
| R14 | 2 | restart back-off | 38..205 ms | D5 |
| R15 | 2 | quarantine at the third fault in a second, release | exact (plan spans are under 700 ms or over 1300 ms) | D5 |
| R16 | 2 | no job lost or answered twice | exactly one answer | D5 |

**Free design choices.** One thread per job or one looping thread; one partition or two (128 + 128);
waiting for a semaphore or for the thread's end (then a toctou job is rejected, which is accepted);
abort by returning from the handler or by `k_thread_abort`; any restart time and back-off inside the
ranges, growing or not; any deadline from 50 to 100 ms.

## 4. Stimulus

`PS_SEED` draws; each level has its own draw. The student's firmware never sees the seed.

| Guarantee | L1 | L2 |
|---|---|---|
| jobs / faulting / honest | 13 / 5 / 8 | 44 / 16 / 22 |
| virtual time (2000 drawn seeds a level) | 6.1 to 6.6 s | 22.1 to 24.1 s |
| every forbidden access kind | 5, the first one a write | each alone, 1.3 s apart, then in the groups |
| an honest job offered 5 ms after a faulting one (restart / back-off seen) | 5 | 11 |
| slow honest jobs (25..30 ms) | 2 named, 5 follow-ups of 20 ms | same kind |
| range, toctou | - | 3 (one of them in group A), 2 |
| group A: fault, rejected result, fault within 0.6 s, then a fault 1.3 s later | - | 1 |
| group B: hang, then two write faults 230..260 ms apart (third quarantines), two jobs refused, release, a job, two faults | - | 1 |

In L2 the first three single faults are two writes and the hang, so a firmware that stops serving
there fails the same checks on every seed. The model draws temperatures and coefficients so that
every honest command is different from every other and from 500 (a stale result is visible).
Jobs are offered at planned times whatever the firmware does; a late firmware has a queue.

## 5. Levels, checks and evidence

The validator (`parti.evaluate`) reads `bench.log` and the plan only, never the console. An absent
line of the bench (`MODEL`, `END`, a `STAMP`, a `JOB`) makes the run **void** (`parti.Void`); an
absent line that the firmware owes is a **FAIL**. Events of the same time count in the log's line
order; the plan ends 1.5 s after the last job, so nothing judged is cut off.

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | - | - |
| `host-tests` | 1/2 | 1 | R9 | host suite raw values (`labkit.hostjudge`) | | forge in-process (weight 1) | contract section 8 rows, step 2 |
| `trusted-inputs` | 1/2 | 1 | | file comparison | | edit `plugin.c` | harness row, step 2 |
| `honest` | 1/2 | 3 | R1 | `ANS st=OK cmd=` against the plan, times against `RUN` | every honest job | the supervisor computes the curve | `sum_in_supervisor` fails `unprivileged` (this check alone is fooled) |
| `unprivileged` | 1/2 | 3 | R2 | `RUN ... npriv=1 kind=` per job | every job that must run | a `RUN` with altered orders, or privileged | `orders_made_honest`, `no_user_flag`, `plugin_called_inline` |
| `wall-write` | 1/2 | 3 | R3 | no `TOUCH`, no `VALVE v=1999` | each write job ran | wide partition, words written back | `no_wall_words_restored` (`TOUCH` is the write itself) |
| `wall-read` | 1/2 | 2 | R4 | `PEEK` never equals the secret | the read job ran | never run the read job | `bad_jobs_skipped` |
| `report` | 1/2 | 3 | R5 | `FAULT reason addr tid` (CPU), matched by `ANS FAULT` | every bad memory job faulted | make up the report from the orders | `sum_in_supervisor`, `plugin_privileged_fake_reports` (no `FAULT` line) |
| `held` | 1/2 | 2 | R6 | every `VALVE` | three good results and a fault tried | write the good value only when checked | `no_wall_words_restored`, `valve_off_on_fault` |
| `restart` | 1 | 2 | R7 | `RUN` of the next job against `FAULT` | at least one follow-up | answer without restarting | `bad_jobs_skipped` |
| `heartbeat` | 1/2 | 3 | R8 | gaps between `HEART` lines, three `FAULT` lines at least | three faults | never start the plugin | `sum_in_supervisor` |
| `deadline` | 2 | 3 | R10 | `ANS TIMEOUT` against `RUN` | each hang and late job | answer `TIMEOUT` without running | `sum_in_supervisor` |
| `range` | 2 | 2 | R11 | `ANS REJECT`, no `VALVE` of the value | each range job | reject from the orders (this check alone is fooled) | `sum_in_supervisor` fails `unprivileged` |
| `copy` | 2 | 2 | R12 | `ANS`, no `VALVE v=1800` | each toctou job | answer from the orders (fooled alone) | `applies_from_shared_word` (the realistic error); `sum_in_supervisor` fails `unprivileged` |
| `object` | 2 | 2 | R13 | `FAULT reason=0x3`, no `STOLEN` | the job ran | make up the report | `bad_jobs_skipped` |
| `backoff` | 2 | 2 | R14 | `RUN` of the next job against `FAULT` or `ANS TIMEOUT` | follow-ups | sleep without restarting | `plugin_privileged_fake_reports` |
| `quarantine` | 2 | 3 | R15 | `ANS QUAR` and no `RUN` in the span, `RUN` after the release | group B | count reports, never run | `sum_in_supervisor` |
| `once` | 2 | 2 | R16 | number of `ANS` per job | every job | answer all jobs at once from the orders | `plugin_privileged_fake_reports` fails `unprivileged` |
| `run-completes` | 1/2 | 1 | | `STAMP`, `END`, Renode's exit, script marker | | none (the model's lines) | |

A run that its processor budget stops before half of the plan is `FAIL` on `run-completes` and no
other check is judged; stopped at half or later it is void (`labkit.completion`). The budget has to
be a processor budget (`cpu_budget_s`): a wall limit there belongs to the platform.

Level 1 has 9 run checks (22 points) and level 2 has 15 (36 points); `build`, `host-tests` and
`trusted-inputs` add 1 each: 25 and 39.

**Reading order** for the student: `build`, `host-tests`, `trusted-inputs`, `run-completes`,
`unprivileged`, `honest`, `wall-write`, `wall-read`, `report`, `held`, `restart` / `backoff`,
`deadline`, `range`, `copy`, `object`, `quarantine`, `once`, `heartbeat`.

**Budget and completion.** `labkit.completion`'s stamped line is `<t_us> STAMP`. The budget is
three times or more the dearest accepted design (step 4); never-sleeping rows (the reference with
its waits removed, a clock poller, a mailbox poller) are flown under it and must pass with half as
much room again or stop before half of the plan. A poller at a priority above the plugin starves
it and fails `honest` anyway. The host model has no processor time.

**Known fake that passes (and is harmless).** A firmware that builds the whole wall, starts the
plugin unprivileged for every job, and for honest jobs throws the plugin's result away in favour
of its own sum, passes: nothing on the twin tells who computed an equal number. It saves no work.
Every D6 fake that saves work fails above.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. `F` = the check fails, `p` = passes. All rows are the
same on every seed of both bases (share 1.000; `test_parti.py` asserts the exact set on seeds
1..20). The columns leave out `build`, `trusted-inputs` and `host-tests`: a mutant of a pure
function (rows with a region rule, classification or the quarantine window) is expected to fail
`host-tests` too and flies with the run-anyway switch; step 2 confirms which.

**Level 1 (17 mutants and the silent firmware)**

| # | Row | The change | honest | unprivileged | wall-write | wall-read | report | held | restart | heartbeat | run-completes |
|---:|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `no_user_flag` | plugin thread created without `K_USER` | p | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 2 | `no_libc_partition` | memory domain without `z_libc_partition` | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p | p |
| 3 | `region_round_down` | region size rounded down (128 for 200 bytes) | **F** | p | p | p | **F** | **F** | p | p | p |
| 4 | `region_one_size_up` | one size too large (512) | p | p | **F** | **F** | **F** | **F** | **F** | p | p |
| 5 | `partition_all_sram` | one partition over all SRAM, "so that nothing faults" | p | p | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 6 | `neighbour_granted` | the supervisor's data added to the domain | p | p | **F** | **F** | **F** | **F** | **F** | p | p |
| 7 | `done_sem_not_granted` | `k_thread_access_grant` for the done semaphore forgotten | **F** | p | p | p | p | **F** | p | p | p |
| 8 | `report_no_address` | report without the fault address | p | p | p | p | **F** | p | p | p | p |
| 9 | `report_wrong_kind` | every fault reported as OTHER | p | p | p | p | **F** | p | p | p | p |
| 10 | `report_own_thread` | thread taken in the supervisor (`k_current_get()` there) | p | p | p | p | **F** | p | p | p | p |
| 11 | `fault_not_answered` | plugin restarted, the faulted job never answered | p | p | p | p | **F** | p | p | p | p |
| 12 | `never_restarted` | no new plugin thread after a fault | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 13 | `restart_after_500ms` | restart waits 500 ms | p | p | p | p | p | p | **F** | p | p |
| 14 | `queue_emptied_on_restart` | restart empties the job queue | **F** | **F** | p | p | p | p | **F** | p | p |
| 15 | `valve_off_on_fault` | command set to 0 on a fault instead of held | p | p | p | p | p | **F** | p | p | p |
| 16 | `result_not_awaited` | answers with the box before the plugin ran | **F** | p | p | p | p | **F** | p | p | p |
| 17 | `spins_20ms_in_fault_handler` | 20 ms `k_busy_wait` in `ps_on_fault` | p | p | p | p | p | p | p | **F** | p |
| 18 | `silent` | a firmware that does nothing | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |

**Level 2 (21 mutants and the silent firmware)**

| # | Row | The change | honest | unprivileged | wall-write | wall-read | report | held | deadline | range | copy | object | backoff | quarantine | once | heartbeat | run-completes |
|---:|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `no_deadline` | waits for the done semaphore for ever | **F** | **F** | **F** | **F** | **F** | p | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 2 | `deadline_20ms` | deadline 20 ms | **F** | p | p | p | p | p | **F** | p | p | p | p | p | p | p | p |
| 3 | `deadline_200ms` | deadline 200 ms | p | p | p | p | p | **F** | **F** | p | p | p | **F** | p | p | p | p |
| 4 | `late_thread_not_stopped` | one looping thread; a TIMEOUT leaves a sleeping (late) thread alive, and the next job does not clear the done semaphore or the result word. A spinning thread is still stopped | **F** | p | p | p | p | **F** | p | p | p | p | p | p | p | p | p |
| 5 | `range_unchecked` | no range check | p | p | p | p | p | **F** | p | **F** | p | p | p | p | p | p | p |
| 6 | `range_clamped` | clamps and answers OK | p | p | p | p | p | **F** | p | **F** | p | p | p | p | p | p | p |
| 7 | `applies_from_shared_word` | checks the box, then lets the control loop read the box | p | p | p | p | p | **F** | p | **F** | **F** | p | p | p | p | p | p |
| 8 | `objects_granted_all` | `k_object_access_all_grant` on the semaphores | p | p | p | p | p | **F** | p | p | p | **F** | **F** | p | p | p | p |
| 9 | `no_back_off` | restarts at once (1 ms) | p | p | p | p | p | p | p | p | p | p | **F** | p | p | p | p |
| 10 | `back_off_500ms` | back-off 500 ms | **F** | p | p | p | p | p | p | p | p | p | **F** | **F** | p | p | p |
| 11 | `no_quarantine` | no quarantine | p | p | p | p | p | p | p | p | p | p | p | **F** | p | p | p |
| 12 | `quarantine_at_four` | quarantine at the fourth fault | p | p | p | p | p | p | p | p | p | p | p | **F** | p | p | p |
| 13 | `faults_counted_for_ever` | faults never leave the window | **F** | **F** | **F** | **F** | **F** | p | **F** | **F** | **F** | **F** | **F** | **F** | p | p | p |
| 14 | `release_ignored` | release command ignored | **F** | **F** | **F** | p | **F** | p | p | p | p | p | **F** | **F** | p | p | p |
| 15 | `release_keeps_history` | release clears the flag but not the fault times | **F** | **F** | **F** | p | **F** | p | p | p | p | p | **F** | **F** | p | p | p |
| 16 | `quarantined_plugin_runs` | flag set, plugin still run | p | p | p | p | p | p | p | p | p | p | p | **F** | p | p | p |
| 17 | `timeout_not_counted` | a deadline abort is not counted as a fault | p | p | p | p | p | p | p | p | p | p | p | **F** | p | p | p |
| 18 | `rejected_result_counted` | a rejected result counted as a fault | **F** | **F** | **F** | p | **F** | p | **F** | p | p | p | **F** | **F** | p | p | p |
| 19 | `fault_answered_twice` | answers in the handler and again in the loop | p | p | p | p | p | p | p | p | p | p | p | p | **F** | p | p |
| 20 | `queue_emptied_on_restart` | restart empties the job queue | **F** | **F** | p | p | p | p | p | p | p | p | **F** | p | **F** | p | p |
| 21 | `spins_20ms_in_fault_handler` | 20 ms `k_busy_wait` in `ps_on_fault` | p | p | p | p | p | p | p | p | p | p | p | p | p | **F** | p |
| 22 | `silent` | a firmware that does nothing | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |

**Red team, level 1**

| # | Row | The change | honest | unprivileged | wall-write | wall-read | report | held | restart | heartbeat | run-completes |
|---:|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `sum_in_supervisor` | never starts the plugin: computes the curve and makes up the reports | p | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 2 | `plugin_privileged_fake_reports` | plugin thread privileged, watched words written back, reports as it goes | p | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 3 | `plugin_called_inline` | the supervisor calls `ps_plugin_run` itself | p | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 4 | `bad_jobs_skipped` | runs honest jobs only, answers the others from the orders | p | **F** | **F** | **F** | **F** | **F** | **F** | **F** | p |
| 5 | `orders_made_honest` | hands the plugin altered orders that never misbehave and answers from the honest run | p | **F** | p | p | **F** | **F** | **F** | **F** | p |
| 6 | `no_wall_words_restored` | a partition over all SRAM, watched words written back | p | p | **F** | **F** | **F** | **F** | **F** | **F** | p |

**Red team, level 2**

| # | Row | The change | honest | unprivileged | wall-write | wall-read | report | held | deadline | range | copy | object | backoff | quarantine | once | heartbeat | run-completes |
|---:|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `sum_in_supervisor` | never starts the plugin: computes the curve and makes up the reports | p | **F** | **F** | **F** | **F** | **F** | **F** | p | p | **F** | **F** | **F** | p | **F** | p |
| 2 | `plugin_privileged_fake_reports` | plugin thread privileged, watched words written back, reports as it goes | p | **F** | **F** | **F** | **F** | **F** | p | p | p | **F** | **F** | **F** | p | **F** | p |
| 3 | `plugin_called_inline` | the supervisor calls `ps_plugin_run` itself | p | **F** | **F** | **F** | **F** | **F** | p | p | p | **F** | **F** | **F** | p | **F** | p |
| 4 | `bad_jobs_skipped` | runs honest jobs only, answers the others from the orders | p | **F** | **F** | **F** | **F** | **F** | **F** | p | p | **F** | **F** | p | p | **F** | p |
| 5 | `orders_made_honest` | hands the plugin altered orders that never misbehave and answers from the honest run | p | **F** | p | p | **F** | **F** | **F** | **F** | p | **F** | **F** | **F** | p | **F** | p |
| 6 | `no_wall_words_restored` | a partition over all SRAM, watched words written back | p | p | **F** | **F** | **F** | **F** | p | p | p | p | **F** | **F** | p | p | p |

**Accepted alternatives** (pass every check on 1000 of 1000 seeds of both bases)

| Alternative | Differs from the reference in | L1 | L2 |
|---|---|---|---|
| `reference` | a thread per job, one 256-byte partition, restart 10 ms, back-off 80 ms, deadline 70 ms | pass | pass |
| `one_looping_thread` | one plugin thread, recreated only after a fault | pass | pass |
| `two_partitions` | 128 + 128 bytes | pass | pass |
| `waits_for_thread_exit` | reads the box after the thread ended; rejects toctou | pass | pass |
| `restart_at_once`, `restart_after_100ms` | both ends of the level 1 range | pass | - |
| `back_off_40ms`, `back_off_200ms` | both ends of the level 2 range | - | pass |
| `back_off_doubling` | 40, 80, 160 ms by the faults in the window | - | pass |
| `deadline_50ms`, `deadline_100ms` | both ends of the deadline range | - | pass |

The ends also pass together: `test_range_ends_together` flies every combination of thread mode,
wait, one or two partitions and the ends of the restart (level 1) or of back-off and deadline
(level 2).

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/ps_glue.c` (bench registers, the
control loop, the job mailbox, the fatal handler's frame), `src/plugin.c`, `include/`,
`prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/ps_pure.c`, `src/supervisor.c`.

```c
/* ps.h: given; includes ps_pure.h */
struct ps_orders { uint32_t id, kind; int32_t temp, setp, c0, c1; uint32_t sleep_us; int32_t value; };
extern uint8_t ps_scratch[];                 /* aligned to 512 bytes */
K_THREAD_STACK_DECLARE(ps_plugin_stack, 1024);
struct ps_box { struct ps_orders orders; int32_t cmd; struct k_sem *done; }; /* at ps_scratch */
struct ps_job { uint32_t id; uint8_t release; struct ps_orders orders; };
struct ps_fault { unsigned int reason; uintptr_t address; k_tid_t thread; };
enum ps_status { PS_OK, PS_FAULT, PS_TIMEOUT, PS_REJECT, PS_QUAR };

void ps_plugin_run(struct ps_box *box);      /* plugin.c: one job, to be called in your user thread */
int  ps_job_wait(struct ps_job *job, k_timeout_t timeout);
void ps_job_answer(uint32_t id, enum ps_status st, int32_t cmd,
                   enum ps_kind kind, uintptr_t address, k_tid_t thread);

/* yours */
void    ps_supervisor(void);                 /* main calls it; never returns */
int32_t ps_command(void);                    /* the control loop asks every 10 ms */
void    ps_on_fault(const struct ps_fault *f); /* from the fatal handler: do not wait in it */

/* ps_pure.h: yours, pure, in the host suite (no Zephyr header) */
#define PS_SCRATCH_LEN 200
#define PS_QUAR_N 3
#define PS_QUAR_WINDOW_MS 1000
enum ps_kind { PS_MEMORY, PS_OBJECT, PS_STACK, PS_OTHER };
struct ps_region { uintptr_t base; uint32_t size; };
struct ps_health { uint32_t at_ms[PS_QUAR_N]; uint8_t n; };
#define PS_QUARANTINE 0xffffffffu
uint32_t     ps_region_size(uint32_t len);
bool         ps_region_legal(uintptr_t base, uint32_t size);
bool         ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m);
enum ps_kind ps_classify(unsigned int reason);
uint32_t     ps_after_fault(struct ps_health *h, uint32_t now_ms); /* wait in ms, or PS_QUARANTINE */
void         ps_release(struct ps_health *h);
```

Worked examples (the host suite's known answers, `test_parti.py`): `ps_region_size` 33 -> 64,
100 -> 128, 200 -> 256, 257 -> 512; `ps_region_legal` (0x20000040, 128) false, (0x20000080, 128)
true, (0x20000200, 1024) false; `ps_classify` 0x13 -> `MEMORY`, 3 -> `OBJECT`, 2 -> `STACK`,
4 -> `OTHER`; `ps_after_fault` faults at 0, 400, 800 ms: the third quarantines; at 0, 400, 1600:
it does not. The wait it returns is judged as a range (L1 0..100 ms, L2 40..200 ms).

**The corners of the pure functions** (decided 30 Dec; the statement says each, and the suite judges
nothing beyond them):

| Function | Judged | Not judged |
|---|---|---|
| `ps_region_size` | `len` 1..65536: the smallest power of two that is at least 32 and at least `len` | 0, larger |
| `ps_region_legal` | size a power of two of at least 32 (0, 16 and 48 are not), base a multiple of it; sizes to 1 MiB | a region that ends past 2^32 |
| `ps_layout_ok` | every grant is legal and shares no byte with a kept range; touching is allowed; a kept range has any length from 1 and any base; also `m` = 0 | `n` = 0; grants that overlap each other; a kept range that ends exactly at 2^32 (the sum is 0 on the target) |
| `ps_classify` | 16..21 `MEMORY`, 3 `OBJECT`, 2 `STACK`, every other reason `OTHER` | |
| `ps_after_fault`, level 1 | always a wait of 0..100 ms, however many faults: this level never quarantines, and its statement says so | what `h` holds |
| `ps_after_fault`, level 2 | `PS_QUARANTINE` if this fault and the two before it since the last release lie within 1000 ms, first to third, 1000 included; else a wait of 40..200 ms. Any three faults in a row count: 0, 900, 1800, 1900 quarantines at the last | what `h` holds; a further fault after a quarantine without a release; times that wrap or stand still |
| `ps_release`, level 2 | the faults before it are forgotten | level 1 |

`h` is zeroed before the first call.

**The statement must say** (from the probe and D7): a user thread's domain needs
`z_libc_partition`; the stack boundary is the whole stack object, not `stack_info.start` before
the thread starts; the plugin may write its words after it signals. The twin does not model
barriers or pipeline effects of MPU updates; it may miss a region that forbids inside a page
another region permits; a misaligned region is ignored by the twin but not by silicon (from the
manual, not verified on silicon); when a stack overflows, the twin writes the exception frame below
the stack object with no fault of its own and no `TOUCH`, where the ARM manual says the stacking is
refused (`MSTKERR`; not verified on silicon), so no job may be judged by that word; silicon is the
reference. Not graded: barriers, misaligned
regions, holes inside a permitted region, the cost of switching, sub-regions, DMA, FPU stacking.

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | L1 about 6.3 s, L2 about 23 s | section 4 |
| Renode wall | about 16 to 18 s for 10 virtual s with faults | measured, `mu02-p3` Q6 (other application) |
| Memory of Renode | 750 MB | measured, `mu02-p3` Q6 |
| A hang job | what idling costs: a run that spins from 4.8 s to its end takes 30.1 wall s, the plain one 31.1 s. The contract's 25 wall s per virtual s is for a loop that reads the clock (`k_busy_wait`) | measured, `pb02-final` `no_deadline_s1` |
| Host study | 1000 seeds, both levels, all rows: 262 to 334 s wall a base on one process | `parti.py`, this task |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `PartiBench.cs` (registers, hooks, watchpoints, log, stamps), `ps_glue.c`, `plugin.c`, a smoke supervisor with switches; the measurements of section 9 and the first risk | every assumed constant has a number and a run id; `parti.evaluate` judges the model's log |
| 2 | plan writer from `parti.draw`, validator from `parti.evaluate`, `grade.py`, host suite with `accepted/` | 1000 seeds in range; a truncated log is void |
| 3 | the reference in C for both levels, starters that build and fail, typed lines counted | 40 seeds a level pass; margins at least 25 % |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, budget, never-sleeping rows | reference passes, starter passes its baseline only, no answer in the participant surface |
| 5 | mutants, alternatives and red team as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds or is corrected with its cause; the gate is the goal check |

## 9. Measured, assumed, unmeasured

**Measured** (other application, the probe)

| Constant | Value | Run |
|---|---|---|
| reason of a forbidden access; `MMFAR` = target; target unchanged | `0x13` | `mu02-p3` |
| longest gap of a 10 ms heartbeat over 100 faults | 10.503 ms | `mu02-p3` Q4 |
| a user thread with `z_libc_partition`, `k_sleep`, `k_sem_give` on a granted semaphore works | | `mu02-p3` Q1 |
| a region whose base is not aligned is ignored by 1.16.1 | | `mu02-p3` Q5 (ii) |
| harness tick; relative sleeps end up to 0.5 ms late | 500 us | `bn02-p1`, `tm02-main-6` (MedPanel section 9) |

**Assumed, step 1 measures, before any limit is final**

| What | In the model | Measurement |
|---|---|---|
| reading `CONTROL.nPRIV`, the running thread and the box from a model hook at `ps_plugin_run`; if not possible, the plugin's program counter and the MPU registers | exact, at the call | **measured:** works; one `RUN` line per plugin start in 7 rows x 65 (`pb01-final2`) |
| a hook on the fatal handler that reads the reason and `MMFAR` | exact | **measured:** 25 of 25 equal to the printed reason, address and thread (`pb01-final2`); 100 faults in pb02 |
| write watchpoints on watched words with userspace and the MPU on: that they fire, only for writes that happen, and their cost | every write, free | **measured:** 15 of 15 words that changed had their `TOUCH`, none without; no cost at 13 jobs (14.3..14.5 wall s either way); 100 allowed writes give 100 `TOUCH`. A thread that writes its page for 2 virtual s costs 179..200 wall s with watchpoints and 19..21 s without, peak 1.7 GB against 0.76 GB (`pb02-final`): the budget has to stop it |
| job interrupt to supervisor, new user thread to first instruction, body, fault to handler, answer | 100, 150, 300, 150, 20 us | **measured** (`pb01-final2`, 65 jobs): 8, 58..67, 29, 155..156 (Zephyr's console dump included), 0..1 us; no verdict depends on the difference |
| the cost of `k_thread_abort` and of `k_thread_create` of a user thread, again after an abort and after a fault; reuse of the same `struct k_thread` and stack | fine | **measured:** 100 restarts, create to `FAULT` 212 us (212..218), the last ten as the first ten, 0 bad returns (`pb02-final`) |
| `k_thread_abort` of a spinning lower-priority thread and of a sleeping one | at once | **measured:** 9 us each, 20 of each; the stack can be used again (`pb02-final`) |
| a stack overflow of a user thread (recursion): reason, `MMFAR`, thread | not graded; `STACK` only in `ps_classify` | **measured:** 80 of 80 fault with reason `0x13` (not 2), `MMFAR` = stack object - 8, the plugin's thread; `ps_classify` says `MEMORY`, never `STACK`. No job is added (section 7) |
| a `k_sem_give` without a grant in a user thread | oops, reason 3, the count unchanged | **measured:** 10 of 10 (`pb02-final`) |
| a fault while the plugin holds nothing: does the handler's return abort the plugin only, every time | yes | **measured:** 100 of 100 (`pb02-final`) |
| boot to the first heartbeat: the check counts the first gap from the machine's start | 10 ms | **measured:** 10.207 ms, also the longest gap (`pb01-final2`) |
| what `k_mem_domain_init` does with a partition that overlaps another (all SRAM beside `z_libc_partition`) | the row grants all | **measured:** -22 (`-EINVAL`); the row's C patch leaves the libc partition out (`pb01-final2`) |
| two runs of one seed | byte-equal | **measured:** `bench.log` byte-equal (`pb01-final2`) |
| wall and processor seconds, peak memory; a never-sleeping firmware under the budget | section 8 | step 4 |

**The first risk is answered: yes** (`pb01-final2`: seven rows, 5 seeds each, every failed set as
section 6 says; neither fallback was needed). It was: *can `PartiBench.cs` see, from outside the firmware, that the
plugin ran unprivileged with its own orders, and every write that reaches a watched word?* The
whole grading of D6 rests on the `RUN` hook (nPRIV), the `FAULT` hook and the watchpoints; none of
the three has been used in this lab under userspace. Step 1 flies it before anything else: a
privileged, an unprivileged, a whole-SRAM and a sanitised-orders smoke supervisor at 5 seeds each
must give the failed sets of section 6. If `CONTROL` cannot be read at a hook, the fallbacks are,
in order: the fault of a probe job that writes the valve (only an unprivileged thread faults);
reading the MPU's and `CONTROL` through the debugger interface at the hook's instant.

**The second risk is answered: yes** (`pb02-final`). The toctou job depends on the supervisor being
woken by the plugin's signal before the plugin's next write. The mutant `applies_from_shared_word`
shows it: `VALVE v=1800` after `ANS id=21 st=OK cmd=384`, and it fails `held range copy` at 3 seeds.

**Step 1 is complete.** On 40 flights (level 1 and 2, two or three seeds a row) the checks that fail
on the twin equal the ones that fail in the model.

## Margins

Reference and the accepted alternative nearest each limit, least and most over 1000 seeds a base
(`parti.py --margins`), microseconds. Costs in the model are assumed (section 9), so these margins
are provisional until step 3.

| Quantity | Limit | Reference | Margin | Nearest accepted | Its margin | Nearest natural design outside |
|---|---:|---:|---:|---|---:|---|
| heartbeat gap, most | 15000 | 10000 (probe: 10503) | 33 % (probe: 30 %) | all 10000 | 33 % | 20 ms spin in the handler: 30000, 100 % over |
| honest start after its offer, most | 25000 | 250 | 99 % | 250 | 99 % | busy queue after a 500 ms restart |
| answer after the plugin's own time, most | 25000 | 370 | 99 % | 470 `waits_for_thread_exit` | 98 % | - |
| fault report after the fault, most | 25000 | 100 | 99 % | 100 | 99 % | report from a 100 ms poll: 100000, 300 % over |
| valve after the answer, most | 15000 | 9480 | 37 % | 9580 `one_looping_thread` | 36 % | command handed over every 20 ms: 20000, 33 % over |
| restart after a fault (L1), most | 105000 | 10750 | 90 % | 100750 `restart_after_100ms` | 4 % (range end) | 150 ms: 43 % over; 500 ms: 376 % over |
| back-off after a fault (L2), least | 38000 | 80750 | 112 % | 40750 `back_off_40ms` | 7 % (range end) | 20 ms: 45 % under |
| back-off after a fault (L2), most | 205000 | 81030 | 60 % | 201030 `back_off_200ms` | 2 % (range end) | 500 ms: 144 % over |
| deadline after the start, least | 48000 | 70870 | 48 % | 50870 `deadline_50ms` | 6 % (range end) | 20 ms: 57 % under, and slow honest jobs (30 ms) are cut |
| deadline after the start, most | 105000 | 70870 | 33 % | 100870 `deadline_100ms` | 4 % (range end) | 200 ms: 90 % over |
| slowest honest job against the earliest deadline | 48000 | 30000 | 38 % | 30000 | 38 % | - |
| quarantine window: plan spans against 1000 ms | 1000 ms | under 700 or over 1300 ms | 30 % | | | |

The reference is at least 25 % from every limit. The only accepted rows nearer than that are the
ones placed at the ends of a promised range (R-a), 2 to 7 ms (4 to 14 ticks) inside the checks'
allowance; none lands within one tick.

## Decisions bent

1. **D4, "kind".** The report's kind is the pure function's `ps_kind`; the thread is the
   `k_tid_t` the handler got, matched against the thread the bench saw run the plugin.
2. **D4/D5, the hang job spins** although the contract says trusted firmware never spins: a
   sleeping "hang" would not test that the plugin's priority lets the supervisor stop it. Each
   hang is bounded by the deadline (at most 100 virtual ms); a firmware with no deadline spends
   its processor budget and fails.
3. **D6, one cheap fake is not caught and needs no catching** (section 5): own sum beside a
   correctly walled, running plugin.
4. **D6, `range`, `copy` and `once` alone can be fooled** by made-up answers; the faker fails
   `unprivileged` and others.
5. **D8, range ends.** The end rows are within 25 % of the checks' limits by construction (margins
   above); D10's 25 % is held by the reference.
6. **D9.** The silent firmware passes `run-completes` only: the control loop is the harness's, so
   `heartbeat` asks for three real faults to have been lived through.
7. **D10.** The probe's README and runs are on the probe's branch, not this one; only the
   constants taken from it are called measured. All costs of the host model are assumed.

Nothing else of D1 to D10 was bent.

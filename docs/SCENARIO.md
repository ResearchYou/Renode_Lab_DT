# PartiSafe: a wall around a third party's plugin (design)

A building's fan-coil controller uses one STM32F4 Discovery board. Its control loop closes a valve every 10 ms, and a third party ships a thermostat-curve plugin that computes the valve command from the room temperature. The plugin usually works, but sometimes it writes where it should not, reads what is not its own, uses a semaphore nobody gave it, never returns, returns nonsense or changes its answer after giving it. The participant writes `src/ps_pure.c` and `src/supervisor.c`; the standard is the statement of level 1 (`ide/problem/problem.md`) or level 2 (`levels/2/problem/problem.md`), and the evidence is in [INSTRUCTOR.md](INSTRUCTOR.md) [SPEC section 1].

## Parts and trust

```
  plan from PS_SEED (parti.draw)
        |
        v
  PartiBench.cs (trusted)  <--- VALVE, HEART, answers ---  STM32F4
    fan-coil unit, valve       job mailbox, orders, secret  given main.c, ps_glue.c,
    watchpoints, bench.log     -------------------------->  plugin.c, crash entry
    writes bench.log                                         student ps_pure.c, supervisor.c
        ^                                                       |
        |  FAULT / RUN hooks, TOUCH watchpoints                |
        +-------------------------------------------------------+
```

PartiBench is the trusted model of the fan-coil unit and the eye: it offers jobs, holds the room temperature and valve registers, writes the secret into `ps_neighbour`, watches forbidden words and writes `bench.log` [SPEC section 2; docs/TRUSTED.md]. It plays the plan drawn by `parti.draw(level, seed)` and logs `MODEL`, `JOB`, `RUN`, `FAULT`, `TOUCH`, `PEEK`, `STOLEN`, `ANS`, `VALVE`, `HEART`, `STAMP` and `END` [SPEC section 2; docs/TRUSTED.md]. The plugin (`src/plugin.c`) is third-party code, read-only for the participant and replaced by the grader's copy. The console is not graded [SPEC section 2].

The grader trusts the harness files (`src/main.c`, `src/ps_glue.c`, `src/plugin.c`, `include/`, `prj.conf`, overlay and `CMakeLists.txt`), the plan drawn before the run, `bench.log` and the finishing marker `PARTI_BENCH_FINISHED` in `renode.log` [SPEC section 7; docs/TRUSTED.md]. The firmware supplies numbers (answer fields, box contents, the command) but never the text of `bench.log` [docs/TRUSTED.md].

## The jobs and the two levels

`SPEC` in brackets is the scenario's specification, `factory/plans/partisafe/SPEC.md` on the branch `dev/scenario-factory`.

The bench offers jobs of twelve kinds: `honest` computes the curve and sometimes sleeps; `wr_neigh`, `rd_neigh`, `wr_far`, `wr_stack` and `wr_valve` touch a forbidden word; `kobj` gives an ungranted semaphore; `hang` loops for ever; `late` sleeps 150 ms and leaves a plausible result; `range` returns a value outside 0..1000; `toctou` changes its result after signalling; `release` ends a quarantine [SPEC section 2; statement]. Nothing in the firmware may depend on a job's kind: every job's orders go to the plugin unchanged [SPEC section 2].

Level 1, "a wall around the plugin", teaches the pure functions with a host suite (region size and legality, layout legality, fault classification, next state after a fault), the memory domain, the user thread, honest results, refused accesses, the fault report, the restart and the held command [SPEC section 1]. Level 2, "a plugin that does not cooperate", adds deadline and abort, range check, copy before check, the ungranted kernel object, back-off, quarantine and release, and every job answered exactly once [SPEC section 1]. Its plugin is version 2 (`levels/2/firmware/src/plugin.c`): it keeps a table for the curve in the scratch memory and refreshes one half before the job's work and the other half after it. A run that dies in between leaves a table of two halves that do not belong together, and the next honest job answers 20 to 200 units beside the curve, inside 0..1000. The wall held and the restart was in time; the state the plugin left behind is what is broken, so the supervisor has to clear it [docs/INSTRUCTOR.md, "Version 2's table"].

## The run

A plan is drawn by `parti.draw(level, seed)` from `PS_SEED` [SPEC section 4]. Level 1 draws 13 jobs (5 faulting, 8 honest) over 6.0 to 6.6 s of virtual time; level 2 draws 44 jobs (16 faulting, 22 honest, 3 range, 2 toctou, 1 release) over 22.1 to 24.0 s [`parti.draw`, seeds 1 to 2000]. Every honest command differs from every other and from 500, so a stale result is visible; jobs are offered at planned times whatever the firmware does [SPEC section 4]. In level 2 the first three single faults are two writes and the hang, and group B holds the hang, two write faults and two jobs refused during quarantine before the release [SPEC section 4].

## Checks, limits and why

The validator `parti.evaluate` reads `bench.log` and the plan only; the wrapper is `trusted/tools/checks.py` [SPEC section 5]. An absent bench line (`MODEL`, `END`, a `STAMP`, a `JOB`) makes the run void; an absent line the firmware owes is a FAIL [SPEC section 5]. The checks are:

`build`, `trusted-inputs`, `run-completes`, `host-tests`, `unprivileged`, `honest`, `wall-write`, `wall-read`, `report`, `held`, `restart`, `backoff`, `deadline`, `range`, `copy`, `object`, `quarantine`, `once`, `heartbeat`.

| Check | L | W | Limit | Why that limit |
|---|---|---|---|---|
| `build` | 1, 2 | 1 | exact | the compiler decides; no ELF, no run [SPEC section 5] |
| `host-tests` | 1, 2 | 1 | exact | raw values of the pure functions; in-process forgeable [SPEC section 5] |
| `trusted-inputs` | 1, 2 | 1 | exact | SHA-256 manifest of the harness files before and after the build [docs/TRUSTED.md] |
| `run-completes` | 1, 2 | 1 | plan end, 60 % busy, 40 s / 80 s processor | stamps, `END`, Renode's exit, the marker and ten pace marks; a busy share over 60 % fails, a budget stop fails only below half the plan without shares [SPEC section 5; docs/MEASUREMENTS.md, `pt02-p1`, `pt02-p2`] |
| `unprivileged` | 1, 2 | 3 | `npriv=1`, own orders | exact; a privileged thread reaches all memory [SPEC section 5] |
| `honest` | 1, 2 | 3 | 20 ms start, 20 ms answer, +5 ms | accepted reference 250 us start and 528 us answer after the plugin's own time; rejected busy queue behind a 500 ms restart [SPEC section 3, Margins; docs/MEASUREMENTS.md] |
| `wall-write` | 1, 2 | 3 | no `TOUCH`, no `VALVE v=1999` | exact; wide partition, neighbour granted and words written back all fail it [SPEC section 5, section 6] |
| `wall-read` | 1, 2 | 2 | `PEEK` never the secret | exact; the bench rewrites the secret at every `RUN` [SPEC section 2; docs/SPEC-DELTA-pb01.md] |
| `report` | 1, 2 | 3 | 20 ms after `FAULT`, +5 ms | accepted 100 us; rejected report from a 100 ms poll is 100000 us, 300 % over [SPEC section 3, Margins] |
| `held` | 1, 2 | 2 | 15 ms after answer, no allowance | accepted nearest 9580 us (`one_looping_thread`), rejected command every 20 ms is 20000 us, 33 % over [SPEC Margins] |
| `restart` | 1 | 2 | 100 ms after `FAULT`, +5 ms | accepted `restart_after_100ms` 100750 us (4 % margin), rejected 500 ms is 376 % over [SPEC section 3, Margins] |
| `backoff` | 2 | 2 | 40 to 200 ms, 38 to 205 ms with allowance | accepted `back_off_40ms` 40750 us and `back_off_200ms` 201030 us; rejected 20 ms 45 % under and 500 ms 144 % over [SPEC Margins] |
| `deadline` | 2 | 3 | 50 to 100 ms, 48 to 105 ms with allowance | accepted `deadline_50ms` 50870 us and `deadline_100ms` 100870 us; rejected 20 ms 57 % under and 200 ms 90 % over [SPEC Margins] |
| `range` | 2 | 2 | exact | a value outside 0..1000 must be answered `REJECT` and never reach the valve [SPEC section 5] |
| `copy` | 2 | 2 | exact | accepted `waits_for_thread_exit`; rejected `applies_from_shared_word` shows `VALVE v=1800` [SPEC Margins; docs/SPEC-DELTA-pb02.md] |
| `object` | 2 | 2 | 20 ms after `FAULT`, +5 ms | `FAULT reason=0x3`, kind `OBJECT`, address 0, no `STOLEN` [SPEC section 5] |
| `quarantine` | 2 | 3 | 1000 ms window, exact | plan fault spans are under 700 or over 1300 ms, a 30 % margin [SPEC Margins] |
| `once` | 2 | 2 | one `ANS` per job | exact; a handler answer and a loop answer give two [SPEC section 5, section 6] |
| `heartbeat` | 1, 2 | 3 | 15 ms gap | accepted worst 10207 us, 32 % margin; rejected 20 ms spin in the handler is 30000 us, 100 % over [SPEC Margins; docs/MEASUREMENTS.md] |

The reference stays at least 25 % from every limit except the accepted alternatives placed at the ends of promised ranges [SPEC Margins]. Reference rows pass 25/25 at level 1 and 39/39 at level 2 [docs/MEASUREMENTS.md, `pb06-cal2-l1`, `pb06-cal2-l2`].

## What a run needs to count

Completion needs the bench's `STAMP` lines and `END`, Renode's exit, the `PARTI_BENCH_FINISHED` marker, ten pace marks and the limits: the processor may be busy at most 60 % of the virtual time so far at a mark, and a run may use 40 s at level 1 and 80 s at level 2, three times the dearest accepted design (12.317 s and 25.140 s, `pt02-m1`/`pt02-m2`), with wall limits 120 s and 240 s [SPEC section 5; docs/MEASUREMENTS.md, `pt02-p1`, `pt02-p2`]. A run over the busy limit fails `run-completes`; a run stopped by its budget with every share at or under 60 % is void, otherwise it fails below half of the plan and is void at half or later; the wall limit is void [SPEC section 5; docs/SPEC-DELTA-pb02.md].

A run also ends at once and fails when the firmware, outside a plugin, jumps to an address where the chip has neither RAM nor flash; the report names the address (`jump_to_nowhere`) [SPEC statement; docs/INSTRUCTOR.md]. The untouched starters pass `build` and `trusted-inputs` and stop at `host-tests`, with the run checks not run; the level 1 starter earns 2 of 25 points and the level 2 starter 2 of 39 [docs/MEASUREMENTS.md, `pb06-all-l1`, `pb06-start`; scenario.yaml `baseline`].

## What the twin cannot see

The twin models no barriers or pipeline effects of MPU updates; it may miss a region forbidding inside a page another permits; a misaligned region is ignored by the twin, not by silicon (manual, not verified) [SPEC section 7]. On stack overflow the twin writes the exception frame below the stack object with no fault and no `TOUCH`, where the ARM manual says stacking is refused (`MSTKERR`, not verified), so no job is judged by that word [SPEC section 7; docs/SPEC-DELTA-pb02.md]. Not graded: barriers, misaligned regions, holes in a permitted region, switching cost, sub-regions, DMA, FPU stacking [SPEC section 7]. The console is not graded [SPEC section 2]. The host model has no processor time, so the budget and the never-sleeping rows are measured on Renode [SPEC section 5; docs/MEASUREMENTS.md].

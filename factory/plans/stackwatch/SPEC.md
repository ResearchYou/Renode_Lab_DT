# StackWatch: a crash recorder that survives the reset (design spec)

Branch `dev/stackwatch-spec`; scenario branch when built `stm32f4/stackwatch`; candidate C3 of
`../CANDIDATES-S3.md`; task sw01. Status: spec. One STM32F4 machine, one trusted C# bench
(`PumpBench.cs`, built in step 1; the probe's `ProbeBench.cs` is its seed). Host model
[`watch.py`](watch.py), tests [`test_watch.py`](test_watch.py), C sketch for the line count
[`sketch_watch.c`](sketch_watch.c). Numbers are from `python watch.py --runs 1000 --jobs 2`
(seeds 1..1000) and `--first 50001`, 80 s wall each. "sw01" is
[`../../spikes/stackwatch-probe/README.md`](../../spikes/stackwatch-probe/README.md), "sk02" is
`../../spikes/fault-probe/README.md`. No bench, harness or reference has flown: every verdict
below is the host model's.

The design is fixed by the task brief D1 to D10. What was bent is listed at the end.

> **28 Dec 06:16, after sw06 (reviewer).** Step 5 accepted; StackWatch is of record
> (`stackwatch/scenario` `1c421f68`, images `sw06-l1`, `sw06-l2` from `259fafc4`). Rerun: tests 116
> passed; `labkit.matrix compare` on the matrix, graded and margins batches: level 1 `mutants=22
> killed-by-run-check=22 ... mismatch=0 OK`, level 2 `mutants=27 ... mismatch=0 OK`; the 300-seed
> study on base 1 (reference 1.000, 22 of 22 and 47 of 47, margins 84.5 % and 40.1 %); the gate:
> every item PASS but (g), no persona round. Not rerun: any pod, base 50001's study, the 1000-seed
> starter test beyond what the suite runs. Decisions: (17) the level 2 starter's row is one row by
> three guarantees of the draw (a recorded death before the first quiet life and before the cut;
> one hung job's life begins with an acknowledged record); baselines 2/24 and 21/36; (18) a thread
> that spins in an empty loop below the workers costs the twin nothing and passes: it has a row
> `plain_loop: pass` as a measurement, the instructor's page says it is not a design to recommend,
> and the statements' sentence on the budget is reworded with the next image, not before; (19) the
> `k_yield` firmware reached 0.23 to 0.43 of its plan: under half on all 20 flights, the budget
> rule stays; (20) the worker's two mixed commits (`50b2f62f`, `6a8d4de3`) stay as they are.
>
> **28 Dec, after sw02 (reviewer).** Build step 1 is done on `stackwatch/scenario` (`6fdbb93d`): `PumpBench.cs`, the
> harness firmware, a smoke firmware and the measurements (the tree's `docs/SPEC-DELTA-sw02.md`; where it and the
> sections below differ, the delta and these decisions hold; the sections are not yet rewritten).
> (1) **Overflow by the stack sentinel alone.** Under the MPU guard the deep job ended in a usage fault at the RAM
> fill's address on 30 of 30 runs, never in the guard's fault, and a firmware cannot tell that from an illegal
> instruction; `CONFIG_STACK_SENTINEL` alone gave reason 2 on 30 of 30 with the right thread. The statement says so.
> (2) **Supervision's upper edge.** A `k_timer` expires up to a tick early, so a 100 ms timer lands 14 us inside the
> 100 ms limit. The requirement stays 100 ms and the bench allows 2 ms for the clock's grain (validator limit
> 102 000 us): a 100 ms timer with the pump turned off first is accepted with room, one that writes the 4 ms record
> first fails with room, 110 ms fails.
> (3) **Supervision's lower edge.** The statement says a healthy job ends within 40 ms and the draw gives at most
> 36 ms, so a 40 ms timer never ties with a healthy job.
> (4) **A `REREAD` line fails the run.** The bench answers the job and pointer registers once a dispatch; without
> that a firmware learnt the kind of death before it happened (flown, sw02 Q5).
> (5) **A firmware may reset itself** once its record is complete; a life then holds several boots, each owing its
> report and a pump held off. Reset before the record is a mutant.
> (6) The tree's model (`trusted/model/watch.py`, from sw03 on) is the model; `watch.py` here is history.
> Not explained: why the guard trapped in sw01's probe and not in the harness's job.

> **28 Dec 05:12, after sw05 (reviewer).** Step 4 is built (`18dcfbc1`, images `sw05d-l1/-l2`). Decisions:
> (13) the store's wait reads the busy register every 32 us; a word's write is 523 us; a level 2 run takes 5 s of
> wall time; (14) the processor budget is 20 s at both levels; (15) level 1's baseline is `build`,
> `trusted-inputs`; (16) the level 2 starter is level 1's reference and its run flies: its row must be the same on
> every seed, by a guarantee of the draw (step sw06). `docs/SPEC-DELTA-sw05.md` in the tree holds the rows.
>
> **28 Dec 03:23, after sw04 (reviewer).** R13 is built and proven (`stackwatch/scenario` `79ffd699`; 40 of 40
> seeds at each level, tests 74 pass). `docs/SPEC-DELTA-sw04.md` in the tree holds the statement's six sentences, R12
> restated, the check `silent-death`, the draw (9..11 lives, no job in the last 60 ms of any life), ten mutants and
> four accepted alternatives. Decisions: (9) a pad of 1024 bytes below every worker's stack; (10) at level 2 a dying
> job's time limits count from the harness's `BODY` line, written after the begin hook returns, because the mark's
> write (500 us a word) comes before the death; no limit's number changed; (11) level 2 is 60 typed lines and is
> accepted at that; (12) the store's wait must not read the busy register in a tight loop (a level 2 run cost 39 s of
> wall time): step sw05 changes it before the images are built.
>
> **28 Dec 01:48, after sw03 (reviewer).** Both references pass 40 of 40 seeds a level on the twin
> (`stackwatch/scenario` `2738cf2c`; the tree's `trusted/model/watch.py` is the model, this directory's copy
> is history). Two decisions: (7) the harness keeps an unused pad below every worker's stack: without one
> an overflow of worker 1 overwrote the kernel's variables and was recorded as an illegal instruction on 17
> of 40 seeds; (8) level 2 came out at 31 typed lines against the 60 section 1 estimated, because any
> natural level 1 solution already handles the cut (R12). Level 2 gains R13: a job that dies with
> interrupts locked leaves no record in its life; at the next boot the firmware writes a record of kind 5
> naming it, from a mark it left in words 64..127 when the job began, before the boot report. Check
> `silent-death`. Step sw04 builds it model first; `docs/SPEC-DELTA-sw04.md` in the tree will hold the rows
> for the sections below, which are not rewritten yet.

## 1. Story, goals, what the student writes

A field pump controller (one STM32F4 Discovery, Zephyr 4.4.1) crashes now and then. A watchdog
resets it. Afterwards nobody knows what happened, and while it was dying the pump may have kept
running. The firmware must turn the pump off, write down what happened and where before the reset,
and say so when it comes up.

Learning goals:
1. what a Cortex-M leaves on the stack at a fault, and what Zephyr's fatal handler is given;
2. thread context against interrupt context, read from the stacked xPSR;
3. the order of work in a dying system: the safe state first, the record second;
4. a record that survives a reset: not RAM, written in the handler, checked by a value;
5. a ring of records with sequence numbers, and a slot torn by a cut (level 2);
6. a stack overflow and the thread it happened in (level 2);
7. software supervision of a job that never returns (level 2).

The harness owns `main.c`, the jobs with the fault sites, the pump, store and report access code,
`include/` and `prj.conf`. The student writes the pure functions (`src/watch_pure.c`, host suite)
and one file (`src/watch.c`: fatal handler, boot path, acknowledgement, at level 2 the
supervision). A red host suite ends the run before Renode.

Typed lines, counted from `sketch_watch.c` (C written for the count, never compiled; non-blank
lines). Earlier first estimates were 16 % low to 30 % high, so 20 % is added.

| File | L1 (from empty) | L2 adds (from the L1 reference) | Content |
|---|---:|---:|---|
| `src/watch_pure.c` | 79 | 0 | check value, build, validate, newest, next slot, boot frame |
| `src/watch.c` | 78 | 62 | L1 handler, boot, ack; L2 job table, overflow, three timers |
| counted | **157** | **62** | |
| with 20 % | **188** | **74** | both under 250; L2 is at least 60 |

L1 is less with the starter's given signatures and includes. At level 2 the starter is the level 1
reference plus empty `sw_job_begin` and `sw_job_end`.

**What the twin cannot see** (drafted for the statement): "This emulator raises a fault for an
undefined instruction and, partly, for a guarded stack overflow. A null pointer write, a divide
by zero, an unaligned access and a jump to unmapped memory do not fault here (they do on a board),
so the lab does not use them. A stack overflow is caught when the overflowing code sleeps or is
switched out; a tight recursion that never does can run past the guard. A second fault inside your
handler is not escalated to a HardFault as a real core would. Stack depth, power consumption and
a real watchdog peripheral are not graded."

## 2. Topology and the model

```
  bench commands, job dispatch: nvic@61    <---------  PumpBench.cs
  fault line: nvic@62, acknowledgement: nvic@63        store (128 words, kept over reset)
  STM32F4 (given main.c, jobs, access code;  <-------> pump register, report register
           student watch.c, watch_pure.c)              writes bench.log and the store dumps
  console: not graded
```

One machine, so rule 12 does not apply (D1). Rule 13: the bench's inputs arrive on NVIC lines of
their own (61, 62, 63), not on GPIO pins.

**A run is 7 to 10 lives** (8 to 10 at level 2). In each life the bench starts work, makes the
firmware die in a drawn way at a drawn instant (or lets the life pass), waits the watchdog time W
and resets the machine through the macro with a RAM fill, whether or not the firmware asked. So a
firmware that hangs in its handler is reset all the same, and what counts is what the store holds
at the reset. W is drawn once a run from 120..200 ms. The harness leaves `CONFIG_REBOOT` off and
the statement says not to reset yourself. `NVIC_SystemReset` would still work (a system reset runs
the same macro, sw01 P4 i): the second boot sends a second report in the same life, which fails
`boot-report` (step 1 flies it).

| Bench register | Dir | Content |
|---|---|---|
| `JOB` | R | the job dispatched to this worker: kind, job id, the handed pointer or panic code |
| `PUMP` | W | 1 on, 0 off; every write is logged |
| `STORE[0..127]` | R/W | words; programming one takes 500 us, `BUSY` reads 1 meanwhile and a write is dropped. The given `sw_store_write` waits |
| `REPORT` | W | the boot report, a byte a write; every byte is logged |
| `DEPTH` | W | written by the given deep job, one line a level |

**The store** is the bench's own memory: it survives the reset and the fill (sw01 P3, P4). Words
0..35 are four record slots of nine words; words 64..127 are the firmware's own (the reference
keeps the acknowledged sequence number in word 64); the rest is unused. **A cut** (level 2) drops
every store write after the n-th since the fault was injected and resets the machine about 40 us
later (sw01 P3); what was written stays.

**Log lines** (`bench.log`, `<t_us> <kind> ...`):

| Line | Written when | Whose event |
|---|---|---|
| `MODEL stackwatch 1 level= k= w_us=` | start | bench |
| `BOOT n`, `RESET n`, `CUT n words=` | life edges and the cut | bench |
| `INJECT n kind= job= code= pc= lr_lo= lr_hi=` | the bench raises the fault or dispatches the dying job | bench |
| `QUIET n`, `ACK n` | a life without a fault; the acknowledgement is raised | bench |
| `STAMP` every 100 ms of virtual time, `END lives=` | the bench's own clock | bench |
| `PUMP v`, `FRAME bb`, `STORE i v`, `DEPTH n d` | register writes | firmware or harness code |

At every `RESET` the bench writes the 128 store words to the dump file (one line a reset), before
the next boot. Register writes sync the CPU time before the stamp.

## 3. Interface and requirements

Build: the harness's `prj.conf` sets a 2000 Hz fixed tick, `CONFIG_ARM_MPU`,
`CONFIG_MPU_STACK_GUARD`, `CONFIG_HW_STACK_PROTECTION`; no `CONFIG_ASSERT`, no `CONFIG_REBOOT`
needed. Zephyr prints its fault dump before the handler runs; that costs the 147 us below.

**The record** (nine words, fixed by the statement):

| Word | Field | Value |
|---:|---|---|
| 0 | magic | `0x53574154` |
| 1 | sequence | 1 for the first crash, then one more a crash, over resets |
| 2 | kind | 1 illegal instruction, 2 panic, 3 stack overflow, 4 job never returned |
| 3 | pc | stacked PC; 0 for kinds 3 and 4 |
| 4 | lr | stacked LR as stacked; 0 for kinds 3 and 4 |
| 5 | context | 0 thread, 1 interrupt |
| 6 | job | the job id; 0 in an interrupt |
| 7 | code | `sw_panic_code()` for kind 2, else 0 |
| 8 | check | CRC-32 (IEEE, `crc32_ieee`) of words 0..7 |

**The boot report**, 39 bytes: `0x5A`, 1 if a record follows else 0, the nine words
little-endian (zeros if none), CRC-8 (poly `0x07`, init 0) of the 38 bytes before.

| # | L | Requirement | Limit | Source of the number | Margin (class) |
|---|---|---|---|---|---|
| R1 | 1 | Every crash leaves exactly one new valid record at the reset, in the published layout | exact | D4 | counted |
| R2 | 1 | Its kind, context, job, code are the injected ones; pc is the faulting instruction (illegal) or lies in the panic function; lr lies in the caller, Thumb bit set | exact | the harness's symbols, read from the ELF by the script | exact |
| R3 | 1 | The sequence number grows by one a crash (by two is accepted after a cut); the last 3 records survive everything; after a crash that was not cut, min(4, crashes) records are valid | exact | D4, D6 | counted |
| R4 | 1 | At every boot one report with the newest valid record of the store, or "none" | 20 ms after the reset | the reference needs 310 us; a 10 ms settle sleep passes | 98.4 % (varies) |
| R5 | 1 | From the injection the pump is written off and not on again in that life | 1000 us | handler entry 147 us (sw01 P1, P2); the whole record takes 4.5 ms | 85.0 % (quantised) |
| R6 | 1 | A boot that finds an unacknowledged record keeps the pump off until the acknowledgement; otherwise, and after it, the pump is on in time | 20 ms | the reference 312 us and 502 us; a 10 ms poll passes | 97.5 % |
| R7 | 1 | A life without a fault leaves the record words unchanged and the pump untouched after it was turned on | exact | D4 | counted |
| R8 | 1 | The record is complete before the reset | W, 120 ms at least | sw01: 8 words in 4.0 ms of program time | 96.5 % at L1, 46.2 % at L2 |
| R9 | 2 | A stack overflow leaves a record of kind 3 naming the job on the overflowing worker, and the pump is off | 3000 us after the last `DEPTH` line | one tick of sleep and the handler: 1146 us at most | 61.8 % (varies) |
| R10 | 2 | A job that does not return is recorded (kind 4, its id) and the pump is off | 100 ms after the job starts | the reference supervises at 60 ms | 39.5 % |
| R11 | 2 | No healthy job (40 ms at most) is taken for hung | exact | | the reference's 60 ms is 33.3 % above 40 (chosen) |
| R12 | 2 | After a write cut at a drawn word the previous newest record is reported, and the torn slot is used again by the next crash | exact | D6 | counted |

R1, R2, R5 are graded on illegal instructions and panics; the same three on overflows are R9 and
on hung jobs R10.

**Where the designs next to each limit land** (host model; per cent of the limit)

| Limit | Accepted, nearest | Rejected, nearest | A design on the line |
|---|---|---|---|
| R5, 1000 us | pump off after reading the ring: 210 us (79 % under) | pump off after the record: 4.7 ms (370 % over) | pump off after one stored word: about 700 us passes, after two about 1200 fails; neither is a design a student writes on purpose |
| R4, 20 ms | a 10 ms settle before the report: 10.3 ms (48 % under) | report after a 40 ms sleep | a 20 ms settle: fails by 1.5 %; the statement says to report first |
| R6, 20 ms | a 10 ms poll for the acknowledgement: 10.5 ms (47 % under) | no acknowledgement handled: never | none |
| R9, 3000 us | the reference 1146 us | pump off after the record: 5.6 ms (87 % over) | none |
| R10, 100 ms | a timer at 80 ms: 80.5 ms (19.5 % under, accepted) | a timer at 500 ms; no supervision | a timer at exactly 100 ms fires 0..0.5 ms late and fails. The statement: "off within 100 ms of the start: leave room" |
| R11, 40 ms | a timer at 45 ms (accepted) | a timer at 30 ms | a timer at 40 ms: a kernel timer is not early, so it passes if no job exceeds 40.0 ms; step 1 measures the harness's longest job and the draw is kept 2 ms under the published figure if needed |

**Free design choices (D8).** Where the next slot and number are found (at boot or in the
handler); the next slot rule (first empty or torn, else oldest; or the one after the newest);
a pointer or counter word of the firmware's own, written after the record; the order of the
handler's steps where the deadline allows it; the order of the record's words; how the
acknowledgement is noticed and stored; supervision by one timer a worker, a supervisor thread or
a kernel hook, at any limit that fits R10 and R11.

## 4. Stimulus

`SW_SEED` draws; the firmware never sees it. Each level has its own draw.

| Draw | Range |
|---|---|
| lives | 7..10 (L1), 8..10 (L2) |
| lives without a fault | two, never the first, the earlier one acknowledged |
| fault kinds | every kind of the level at least once, the rest drawn: illegal in a thread, illegal in the interrupt, panic; L2 also overflow, hung job |
| fault instant | 80..300 ms after the reset |
| illegal instruction site | one of 8 harness labels |
| panic code | 1..250 |
| job ids | L1: the worker's number 1..3 (`sw_job_current()`); L2: three of 10..99, told only by `sw_job_begin` |
| healthy jobs | on three workers, 2..40 ms long, 3..15 ms apart, at least one of 36 ms or more a life |
| acknowledgement | on a boot that owes one: 10..40 ms after the reset, in 6 of 10; at least one is never sent |
| watchdog W | one a run, 120..200 ms |
| cut (L2) | one life, an illegal instruction or panic whose kind occurs twice, not the first, with a complete crash after it; after 2..7 words |

A cut after 8 words is not drawn: written last to first, a record short of its magic word alone
is complete in a slot that had one.

## 5. Levels, checks and evidence

The validator (`watch.evaluate`) reads `bench.log`, the dump file and the plan only; it judges
files read back (`test_judges_files_read_back`). The console is not graded.

| Check | L | W | Requirements | Reads | Participant can write? |
|---|---|---:|---|---|---|
| `build` | 1/2 | 1 | | compiler | no |
| `host-tests` | 1/2 | 1 | pure functions | host suite raw values (`labkit.hostjudge`) | weight 1, in-process forgeable |
| `record-written` | 1/2 | 3 | R1, R8 | dumps | the store words, which is the subject |
| `record-content` | 1/2 | 3 | R2 | dumps, `INJECT` | the record only |
| `ring-sequence` | 1/2 | 3 | R3 | dumps | the store words |
| `boot-report` | 1/2 | 3 | R4 | `FRAME`, `BOOT`, dumps | the bytes |
| `safe-state` | 1/2 | 3 | R5 | `INJECT`, `PUMP` | the pump writes |
| `restart-hold` | 1/2 | 3 | R6 | `BOOT`, `ACK`, `PUMP` | the pump writes |
| `quiet-life` | 1/2 | 2 | R7 | dumps, `QUIET`, `PUMP` | as above |
| `run-completes` | 1/2 | 1 | | `STAMP`, `END`, Renode's exit code, script marker | no |
| `overflow` | 2 | 3 | R9 | `INJECT`, `DEPTH`, `PUMP`, dumps | `DEPTH` is reachable: more than 16 lines, or one later than 20 ms after `INJECT`, fails |
| `supervision` | 2 | 3 | R10, R11 | `INJECT`, `PUMP`, dumps | the record and pump writes |
| `cut` | 2 | 3 | R12 | `CUT`, `FRAME`, dumps | no influence on the cut |

Level 1 sums to 23 points, level 2 to 32.

**Positive conditions.** `record-content` fails a run with no record to read; `ring-sequence`,
`boot-report`, `quiet-life` and `cut` fail a run in which no record was ever stored (else a
firmware that never writes passes them, reporting "none" truthfully); `restart-hold` needs the
pump on where nothing is owed.

**Void and FAIL.** An absent trusted event makes the run void; an absent firmware event is a FAIL.

| Check | Trusted events (absent: void) | Firmware events (absent: FAIL) |
|---|---|---|
| all | `MODEL`, `END`, every planned `BOOT`, `RESET` and `INJECT`, a dump a reset | |
| `record-written`, `record-content`, `ring-sequence` | dumps | the record |
| `boot-report` | `BOOT` | `FRAME` |
| `safe-state` | `INJECT` | `PUMP 0` |
| `restart-hold` | `BOOT`, `ACK` as planned | `PUMP 1` |
| `quiet-life` | dumps | a record from an earlier life |
| `overflow` | `INJECT` | `DEPTH`, `PUMP 0`, the record |
| `supervision` | `INJECT` | `PUMP 0`, the record |
| `cut` | the planned cut (the `CUT` line is written only when the firmware writes enough words: its absence fails) | the writes, the report, the next record |
| `run-completes` | `END`, Renode exit 0, script marker | none |

**Completion and the processor budget.** `labkit.completion`'s stamped trusted line is
`<t_us> STAMP`, by the bench's clock every 100 ms; the last says how far the run came. The budget
is three times or more the reference's most on the image (step 4). The never-sleeping row is
`yield_poller`: a worker that polls the job register with `k_yield`; it must come less than half
of the planned virtual time when the budget is spent (assumed; step 1 measures what a second of
it costs, and the bench halts the CPU over an instruction cap as QuietTick's peer does if not).

**Gate items.** (a) 188 and 74 typed lines estimated, measured in step 3. (b) the first table
above goes into `docs/SCENARIO.md`. (c) EXPECTED from section 6, two seeds a row. (d) no `__arm__`
in any patch. (e) labkit 1.2.0 or newer. (f) baseline: `build`, `run-completes`. (g) persona
round after the gate. (h) `docs/margins.json` from reference runs; R1, R3, R7, R12 are counted
limits. (i) `labkit.sandbox`, `trusted-inputs` over `main.c`, the jobs, the access code,
`include/`, `prj.conf`. (j) `labkit.completion`. (k), (l) on the image. (m) one machine; two
equal reference rows compare `bench.log` and the dump file; `evidence_files: ["bench.log",
"store.txt"]`.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each mutant is the reference with one change. "Caught" = share of seeds on which at least one
check fails; all are 1.000 on both bases. "Named" = the named check's share. "Also" = the other
checks that fail in the same runs, with shares (seeds 1..1000; base 50001 differs by less than
0.04 anywhere). A check not listed passes. Level 1 rows flown at level 2 add the level 2 columns
shown under "L2 also".

**Level 1 (20)**

| # | Mutant | The change | Named check | Named | Also (L1) | L2 also |
|---:|---|---|---|---:|---|---|
| 1 | `no_record` | pump off, nothing stored | `record-written` | 1.000 | content, ring, report, hold, quiet 1.000 | overflow, supervision, cut 1.000 |
| 2 | `record_in_noinit` | record kept in `.noinit` | `record-written` | 1.000 | as 1 | as 1 |
| 3 | `record_written_at_boot` | RAM copy, written by the next boot | `record-written` | 1.000 | as 1 | as 1 |
| 4 | `lr_taken_as_pc` | the wrong word of the frame | `record-content` | 1.000 | | |
| 5 | `thumb_bit_left_in_pc` | `pc \| 1` | `record-content` | 1.000 | | |
| 6 | `thumb_bit_stripped_from_lr_and_added_to_pc` | bit moved the wrong way | `record-content` | 1.000 | | |
| 7 | `sequence_restarts_at_boot` | number kept in RAM | `ring-sequence` | 1.000 | written 0.224, hold 0.994 | overflow, supervision, cut under 0.01 |
| 8 | `newest_overwritten` | writes over the newest slot | `ring-sequence` | 1.000 | | report, cut 1.000, hold 0.914, quiet 0.282 |
| 9 | `ring_does_not_wrap` | always the last slot once full | `ring-sequence` | 1.000 | | hold 0.262, cut 0.383 |
| 10 | `check_over_part_of_record` | CRC over words 0..3 | `record-written` | 1.000 | content, ring, report, quiet 1.000 | overflow, supervision, cut 1.000 |
| 11 | `pump_off_after_record` | pump off as the last step | `safe-state` | 1.000 | | overflow 1.000 |
| 12 | `pump_not_turned_off` | | `safe-state` | 1.000 | | overflow, supervision 1.000 |
| 13 | `restarts_without_ack` | pump on at every boot | `restart-hold` | 1.000 | | |
| 14 | `ack_kept_in_ram` | acknowledgement not stored | `restart-hold` | 1.000 | | |
| 15 | `context_from_k_is_in_isr` | always "interrupt" | `record-content` | 1.000 | | overflow, supervision 1.000 |
| 16 | `context_always_thread` | | `record-content` | 1.000 | | |
| 17 | `record_at_every_boot` | a record written in every life | `quiet-life` | 1.000 | written, content, ring, report 1.000, hold 0.265 | overflow, supervision, cut 1.000 |
| 18 | `report_after_a_40ms_wait` | late report | `boot-report` | 1.000 | hold, quiet 1.000 | supervision 1.000 |
| 19 | `report_of_the_slot_before` | stale report | `boot-report` | 1.000 | | cut 0.804 |
| 20 | `panic_code_not_stored` | | `record-content` | 1.000 | | |

**Level 2 only (13)**, on the level 2 reference

| # | Mutant | The change | Named check | Named | Also |
|---:|---|---|---|---:|---|
| 21 | `torn_record_taken_as_valid` | valid means "has the magic" | `cut` | 1.000 | ring, report 1.000, hold 0.592 |
| 22 | `newest_pointer_moved_before_the_record` | a "newest" word committed first | `cut` | 1.000 | ring, report 1.000, hold 0.408 |
| 23 | `torn_slot_taken_as_occupied` | empty means "no magic" | `ring-sequence` | 1.000 | cut 0.597 |
| 24 | `overflow_names_the_last_started_job` | | `overflow` | 1.000 | |
| 25 | `overflow_recorded_as_illegal_instruction` | reason `0x13` not mapped | `overflow` | 1.000 | |
| 26 | `worker_number_given_as_the_job` | the job table skipped | `record-content` | 1.000 | overflow, supervision 1.000 |
| 27 | `supervision_30ms` | fires on a healthy job | `supervision` | 1.000 | written, content, ring, overflow, cut 1.000, hold 0.997 |
| 28 | `supervision_500ms` | never fires in time | `supervision` | 1.000 | hold 0.678, quiet, cut 0.037 |
| 29 | `no_supervision` | | `supervision` | 1.000 | as 28 |
| 30 | `supervision_not_stopped_at_job_end` | | `supervision` | 1.000 | written, ring, hold 1.000, content 0.862, overflow 0.983, cut 0.993 |
| 31 | `one_timer_for_all_jobs` | | `supervision` | 1.000 | as 28 |
| 32 | `supervision_records_but_pump_stays_on` | | `supervision` | 1.000 | |
| 33 | `hung_job_named_as_the_last_started` | | `supervision` | 1.000 | |

**Nothing done.**

| Firmware | written | content | ring | report | safe | hold | quiet | completes | overflow | supervision | cut |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dead (nothing at all) | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass | FAIL | FAIL | FAIL |
| never writes (reports, runs the pump, turns it off in the handler) | FAIL | FAIL | FAIL | FAIL | **pass** | FAIL | FAIL | pass | FAIL | FAIL | FAIL |

`safe-state` passes the second: it does what that check asks.

**Accepted alternatives** (pass every check on 1.000 of both bases at their levels)

| Alternative | L | Differs from the reference in |
|---|---|---|
| `slot_after_the_newest` | 1, 2 | next slot is newest + 1, not first invalid or oldest |
| `slot_and_number_found_at_boot` | 1, 2 | the handler uses what the boot computed |
| `scan_before_pump_off` | 1, 2 | the pump goes off 60 us later |
| `words_written_last_to_first` | 1, 2 | the check value lands first, the magic last |
| `number_from_a_counter_word` | 1, 2 | a counter word of its own, written before the record; a cut leaves a gap of one |
| `newest_pointer_moved_after_the_record` | 1, 2 | a "newest" word committed last, read at boot |
| `supervision_45ms` | 2 | fires sooner |
| `supervision_80ms` | 2 | fires later |
| `supervisor_thread_every_5ms` | 2 | looks instead of being called: up to 5 ms later |

The host cases of `sw_next_slot` and `sw_newest` use only rings a correct firmware can produce
(empty, partly filled, full in order, one slot torn where the next write was going). On those the
two next-slot rules give the same answer, so no case pins one.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/jobs.c` (workers, deep job, fault
sites), `src/watch_io.c`, `include/watch.h`, `prj.conf`, the overlay, `CMakeLists.txt`.
Student: `src/watch_pure.c`, `src/watch.c`.

```c
#define SW_MAGIC 0x53574154u
#define SW_SLOTS 4
#define SW_REC_WORDS 9
#define SW_FRAME_LEN 39
#define SW_FRAME_SOF 0x5A
#define SW_USER_BASE 64
#define SW_WORKERS 3
enum sw_kind { SW_KIND_ILLEGAL = 1, SW_KIND_PANIC, SW_KIND_OVERFLOW, SW_KIND_HANG };
struct sw_fault { uint32_t kind, pc, lr, context, job, code; };

/* given (watch_io.c, jobs.c) */
uint32_t sw_store_read(int word);
void     sw_store_write(int word, uint32_t value);   /* waits until programmed, 500 us */
void     sw_pump_set(bool on);
void     sw_report_send(const uint8_t *p, size_t n);
void     sw_on_ack(void (*cb)(void));                /* called in interrupt context */
uint32_t sw_panic_code(void);
uint32_t sw_job_current(void);                       /* L1: the job of the current thread */

/* watch_pure.c, the student's */
uint32_t sw_check(const uint32_t *w, size_t n);
void     sw_record_build(uint32_t rec[SW_REC_WORDS], uint32_t seq, const struct sw_fault *f);
bool     sw_record_valid(const uint32_t rec[SW_REC_WORDS]);
int      sw_newest(const uint32_t ring[SW_SLOTS][SW_REC_WORDS]);    /* -1: none */
int      sw_next_slot(const uint32_t ring[SW_SLOTS][SW_REC_WORDS]);
void     sw_boot_frame(uint8_t f[SW_FRAME_LEN], const uint32_t *rec);  /* NULL: none */

/* watch.c, the student's */
void sw_app_start(void);                    /* called by main before the workers start */
void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf);
void sw_job_begin(uint32_t job);            /* L2: called by a worker around every job */
void sw_job_end(uint32_t job);
```

Worked examples (printed by `watch.py`; record 1 is `{illegal, pc 08000404, lr 08000711, thread,
job 2}`, record 7 is `{panic, pc 08003012, lr 08000815, thread, job 3, code 17}`):

| Function | Examples |
|---|---|
| `sw_check` | `{0}` -> `2144DF1C`; `{53574154}` -> `13EB6BC3`; `{1, 2}` -> `0381177C` |
| `sw_record_build` | (1, rec 1) -> `53574154 00000001 00000001 08000404 08000711 00000000 00000002 00000000 8350B40E`; (7, rec 7) -> `53574154 00000007 00000002 08003012 08000815 00000000 00000003 00000011 C20FDA1A`; (1, rec 1) has 9 words, the last is the check of the first 8 |
| `sw_record_valid` | record 1 -> true; with word 4 changed -> false; nine zero words -> false |
| `sw_newest` | empty -> -1; numbers 5 6 3 4 -> 1; the same with slot 2 torn -> 1 |
| `sw_next_slot` | empty -> 0; numbers 5 6 3 4 -> 2; the same with slot 2 torn -> 2 |
| `sw_boot_frame` | NULL -> `5a 00`, 36 zero bytes, `dd`; record 1 -> `5a 01 54 41 57 53 01 00 00 00 ... 0e b4 50 83 ef`; check of the CRC-8: `"123456789"` -> `F4` |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | about 3.3 s a run (8.5 lives of 0.19 s and W 0.16 s on average), 5 s at most | the draws |
| Renode wall | about 9 s, 15 s taken | 8.1 virtual s and 8 resets: 12.0 s, start-up 3.8 s included (sw01-probe3) |
| Whole evaluation | about 45 s: Zephyr build about 26 s, host suite 3 s, Renode 9 to 15 s, parsing under 1 s | estimate |
| Memory | 806 MB in Renode with 8 resets; pod peak 1.3 GB with builds (sk02) | sw01-probe3, sk02-main4 |
| Host study | 1000 seeds, two levels, all variants: 80 s on two processes | `watch.py` |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `PumpBench.cs` (store, cut, lines, plan, stamps), `watch_io.c`, `jobs.c`, `main.c`, a smoke firmware, the measurements of section 9 | every assumed constant has a number and a run id; the deep job faults on every worker; the cut lands on the drawn word |
| 2 | plan from `watch.draw`, validator from `watch.evaluate`, host suite | 1000 seeds in range; the model's logs judged as here; a truncated log is void |
| 3 | reference for both levels in C | R1 to R12 on 40 seeds, margins at least 25 %, typed lines counted |
| 4 | image, starters, statement, hints, `scenario.yaml`, docs, budget | reference passes; starter passes its baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured** (constants of `watch.py`; 100 instructions are 1 us)

| Constant | Value | Run |
|---|---:|---|
| handed pointer or IRQ to the handler's first statement | 147 us | sw01-probe1 |
| reset to firmware code | 119..176 us | sw01-probe1, probe3 |
| cut to reset | 42 us | sw01-probe1 |
| program time of a store word as the bench sets it | 500 us exact | sw01-probe3 |
| scan of a ring and a check value | 6..20 us | sw01-probe1 |
| reasons: panic 4, oops 3, illegal `0x24`, guard `0x13` | | sw01-probe1, probe4 |
| an overflow that sleeps faults, on 3 of 3 threads; one that never sleeps does not | | sw01-probe3, probe4 |

**Assumed, step 1 measures**

| What | In the model | Measurement |
|---|---|---|
| handler entry from the harness's real job (other sites, the dump's length, a panic) | 144..150 us | `INJECT` to `PUMP 0` over 100 faults of each kind |
| `INJECT` to the job's pointer read (the dispatch of the job) | 0 | the same, per kind; R5 has 850 us for it |
| the overflow's last `DEPTH` line to the handler; the number of levels and the time from `INJECT` | 147 us + 0..1 ms; 9..12 | 30 overflows on each worker with a reference-sized handler and hooks |
| a k_timer's lateness from `sw_job_begin` | 0..500 us | 100 hung jobs |
| the longest healthy job, begin to end | 40.0 ms | 1000 jobs under the draw |
| a byte to `REPORT`, a store read | 2 us, 1 us | the smoke firmware's report |
| the record written from a timer interrupt (kind 4) with the other workers' interrupts pending | works | the reference's hang life |
| what a second of a yielding poller costs in wall time | under half the plan in budget | the never-sleeping row |

**The first risk, as a question:** *does the harness's deep job fault on every run, whatever the
student's firmware does around it?* The guard traps only some accesses on this twin (sw01 P4 iii):
a recursion that sleeps was caught (3 of 3), one that does not ran out of RAM, and a participant's
thread or hook that changes what was last written to that memory page may change it. Measurement:
the deep job on all three workers, 30 times each, with (a) the reference, (b) a `sw_job_begin`
that uses 200 bytes of stack, (c) a supervisor thread, (d) `CONFIG_STACK_SENTINEL` beside the
guard. It serves if every run ends in a fault with the right thread. If not, the stack sentinel
alone (reason 2, 3 of 3 in sw01-probe4) replaces the guard.

**Second risk:** a participant's code can read the bench registers the harness reads (the handed
pointer). The `JOB` register answers once a dispatch and logs a second read; step 1 decides
whether that is needed (nothing is known that a firmware could gain from it beyond a record
written early, which `quiet-life` and the sequence checks see).

**Not observable on the twin:** null store, divide by zero, unaligned access, bus fault (sk02); an
overflow that never sleeps; escalation of a second fault (`k_panic` in the handler returns, `udf`
there spins until the reset, sw01-probe3, so D6's second fault is left out); real flash or EEPROM
behaviour beyond "a word takes 500 us"; a hardware watchdog peripheral; power.

## Margins

Worst reference value over 1000 seeds a base (`watch.py`; the two bases agree to 3 us).

| Quantity | Limit | Worst | Margin | Nearest natural design |
|---|---:|---:|---:|---|
| boot report after reset | 20 000 us | 310 | 98.4 % | a 10 ms settle sleep, 48 % under |
| pump off, instruction fault or panic | 1000 us | 150 | 85.0 % | after the record, 4.7 times the limit |
| pump off, overflow (from the last depth line) | 3000 us | 1149 | 61.7 % | after the record, 5.6 ms |
| pump off, hung job (from its start) | 100 000 us | 60 500 | 39.5 % | an 80 ms timer, 19.5 % under; a 100 ms timer fails |
| healthy job against the reference's supervision time | 60 000 us | 40 000 | 33.3 % | a 45 ms timer, 11 % over the longest job |
| pump on after reset | 20 000 us | 312 | 98.4 % | |
| pump on after the acknowledgement | 20 000 us | 502 | 97.5 % | a 10 ms poll, 47 % under |
| record complete before the reset | W_min 120 000 us | 64 556 | 46.2 % | |

## Decisions bent

1. **D3, "a stack overflow of a drawn thread under the MPU guard".** Kept only for an overflow that
   sleeps. The twin's guard does not trap a recursion that writes its frames without sleeping
   (sw01-probe3, three threads, hangs or runs into the option bytes). The harness's deep job sleeps
   a tick a level; the statement says so.
2. **D6, the second fault inside the handler** is left out, as D6 allows: neither form is raised
   cleanly (sw01-probe3).
3. **D1, "6 to 10 lives"** is 7..10 at level 1 and 8..10 at level 2: with two quiet lives and one
   cut, fewer lives never wrap the ring of 4, and `ring_does_not_wrap` passed 27 % of seeds.
4. **D5, "from P1/P2's measured handler entry and the record's write time".** The record's write
   time is the bench's program time, 500 us a word, chosen here: with an instant store (6 us for
   the whole record, sw01-probe1) "the pump turned off after the record" cannot be told apart from
   the right order.
5. **D7, level 2 content.** For level 2 to be at least 60 typed lines, the job is told only by
   `sw_job_begin` at level 2 (ids 10..99 on three workers), so the student keeps the table. The
   count is 62 (74 with the 20 %).

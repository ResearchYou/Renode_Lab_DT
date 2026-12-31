# StackWatch: notes for the instructor

## Two levels

| Level | Starter | Typed lines to the reference | Subject |
|---|---|---:|---|
| 1 | stubs | 108 | fatal hook, record, ring, report, pump |
| 2 | level 1's reference and empty hooks | 60 | supervision, overflow, cut, silent death |

Level 2 is 55 lines without comments. It is accepted at that.

## Expected pitfalls

| Seen as | Cause |
|---|---|
| `safe-state` with "PUMP 0 came" 5 ms or more | the pump turned off after the record |
| `record-written` and most later checks | nothing stored, or the check value over too few words |
| `host-tests` only, build fails on `crc8` | Zephyr declares its own `crc8()` with another signature |
| `ring-sequence` after the second crash | the number kept in RAM |
| `restart-hold` | the acknowledgement kept in RAM, or the pump on at every boot |
| `supervision` | one timer for all jobs, a limit under 40 ms, or the record written before the pump goes off |
| `run-completes` | a thread that polls or yields without sleeping |

## Accepted, though not what the reference does

- The firmware resets itself once its record is complete
  ([`self_reset_after_record`](../reference/alternatives-l1/self_reset_after_record/src/watch.c)).
- The handler clears the marks after its record
  ([`handler_clears_the_marks`](../reference/alternatives-l2/handler_clears_the_marks/src/watch.c)).
- A 100 ms supervision time, with the pump off first
  ([`supervision_100ms`](../reference/alternatives-l2/supervision_100ms/src/watch.c)).
- The model also accepts: a next slot after the newest, slot and number found at boot, the ring
  scanned before the pump goes off, words written last to first, a counter word of the number, a
  "newest" pointer written after the record, a 45 or 80 ms supervision time, a supervisor thread
  that looks every 5 ms, one table word cleared at boot, "begun" and "done" words, two words a mark.

## What a student may ask

**"Why did the MPU not catch my overflow?"** The twin's guard does not report it: the harness
builds with the stack sentinel alone, which reports at the next context switch. A board with an MPU
would trap earlier. Both are real techniques; here only the sentinel is graded.

**"Two jobs are unfinished at the death: which one do I name?"** At a silent death and at a power
cut the draw keeps every other job finished, so at most one is unfinished. With two nobody could
tell, and the lab does not ask it.

**"A cut tore my record; is it lost?"** Yes, and it must not count: a torn record has a wrong check
value. The report names the newest complete one, or the silent record if one is owed, and the torn
slot is used by the next record.

## Grading

The grade is one drawn seed. A void evaluation judged nothing and may be run again; a second void
run of the same firmware should be looked at. `host-tests` weighs one point and can be forged by
code in the same process; every area it covers has a run check. `SW_RUN_ANYWAY=1` is for matrix
rows only. A student's own run (seed 1) is not the graded one.

The graded untouched starter of level 2 scores 21 of 36 on every seed: it fails `record-content`
(it records the worker's number, not the job's id), `restart-hold`, `overflow`, `supervision` and
`silent-death` (the draw's guarantees, [SPEC-DELTA-sw06.md](SPEC-DELTA-sw06.md); flown `sw06-graded-l2`).
Level 1's starter scores 2 of 24: its red host suite ends the evaluation.

No wrong firmware of the model is caught on some seeds only (300 seeds on each of two bases).

`run-completes` catches a thread that yields without sleeping (`sw06-d3-l1`, `-l2`). A thread that
spins in a plain loop below the workers' priority does not slow the emulation: it passes every
check (`sw06-d3-l1`, `-l2`, three seeds a level).

## Mutants that end the run or keep state in upper RAM

| Mutant | Levels | What it does |
|---|---|---|
| `jump_to_nowhere` | 1, 2 | after 50 ms of virtual time calls 0x60000001: labkit 1.8.0 stops the run at once, at most 2 s later, and `run-completes` fails |
| `upper_ram` (red team) | 1, 2 | the reference with its store reads served from 0x20020000 and every write mirrored to the store; on the old image sw06-l1 (reset macro fills only 128 KiB) it passed 24/24 (`sw18-upper-old`), and on k18-sw18-l1 the fill of the upper 128 KiB makes it fail `boot-report`, `restart-hold`, `ring-sequence` (`sw18-l1`, seed 819528323); at level 2 on k18-sw18-l2 it fails `boot-report`, `cut`, `restart-hold`, `ring-sequence`, `silent-death` (`sw18-upper-l2`) |

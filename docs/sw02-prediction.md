# sw02 prediction (written before the first pod)

Task sw02, StackWatch build step 1. Spec: `factory/plans/stackwatch/SPEC.md` in the hub. No pod
of sw02 has run when this file is committed. Times are virtual (100 instructions = 1 us).

## Q1: the deep job (30 runs a variant; a tick of sleep a level, 1024-byte worker stacks)

| Variant | Faults of 30 | Reason | Thread | Last `DEPTH` to the handler |
|---|---:|---|---|---|
| a, reference-sized handler | 30 | 19 (guard) | the deep worker | 150..1200 us, median about 700 |
| b, `sw_job_begin` using 200 bytes | 30 | 19 | the deep worker | as a, one level or two fewer |
| c, supervisor thread beside it | 30 | 19 | the deep worker | as a |
| d, sentinel beside the guard | 30 | 2 or 19 (mostly 2) | the deep worker | as a |
| e, sentinel alone | 30 | 2 | the deep worker | as a |

Levels reached: 9 to 12.

## Q2: constants

| Constant | Model | Predicted (bound) |
|---|---:|---|
| `INJECT` to `PUMP 0`, illegal in a thread | 147 us | 170 us (< 250) |
| the same, panic | 147 us | 170 us (< 250) |
| the same, illegal in an interrupt | 147 us | 152 us (< 200) |
| `INJECT` to the pointer read, thread / interrupt | 0 | 10 us (< 30) / 3 us (< 10) |
| `k_timer` lateness from `sw_job_begin` | 0..500 us | min 0, median 250, max 500 |
| longest healthy job, begin to end | 40.0 ms | 40.0 ms (< 40.1) |
| a byte to `REPORT` / a store read | 2 / 1 us | under 1 us each (< 2) |
| record from a timer interrupt, other interrupts pending | works | works |

## Q3: supervision by `k_timer`, pump off from the hung job's start, 20 hung jobs each

| Timer | min / median / max, ms | inside 100 ms |
|---:|---|---:|
| 50 ms | 50.0 / 50.3 / 50.6 | 20 |
| 80 ms | 80.0 / 80.3 / 80.6 | 20 |
| 90 ms | 90.0 / 90.3 / 90.6 | 20 |
| 100 ms | 100.0 / 100.3 / 100.6 | 0 (fails every time) |
| 110 ms | 110.0 / 110.3 / 110.6 | 0 |

No limit puts 80 ms and 100 ms both 25 % away: 80 ms needs a limit of at least 106.7 ms
(80 / 0.75), 100 ms rejected by 25 % needs at most 80 ms (100 / 1.25).

## Q4: cut and self-reset

Cut after n words (n = 0..8 of 9): the slot holds exactly the first n words written, the rest
of the slot is unchanged; the reset lands about 42 us (< 100) after the dropped write; the next
boot reports the newest complete record from before. n = 9: no cut. `sys_reboot` before the
record: the store unchanged, a second boot and report in the same life. After the record: the
record is in the store, the second boot reports it.

## Q5

A firmware that reads the job before the harness gets the pointer and can write a record early.
With one answer a dispatch the harness then gets nothing and the crash does not happen, which
fails the run.

## Q6: cost (level 2 load, 8 to 10 lives)

Renode wall 10 s a run (6..15), processor 10 s, peak RSS 800 MB; log about 800 lines, 15 kB;
the same seed twice: `cmp` equal for the log and the dumps. A `k_yield` loop that reads the job
register: about 8 wall seconds and 8 processor seconds per virtual second (2..25).

# StackWatch, level 2: hangs, overflows, cuts and silent deaths

You have solved level 1. The two files you are given are a correct solution of level 1
(`firmware/src/watch_pure.c` and `firmware/src/watch.c`), with `sw_job_begin` and `sw_job_end`
empty. All of level 1 still holds: the record, the ring, the report, the pump, the acknowledgement,
the two files you may change, the given interface and `sw_store_write`'s cost of about 523 us a word.
A handler has milliseconds before the reset, not microseconds to spare.
As at level 1, the job and pointer registers behind the given functions are the given code's: a
firmware that reads them itself fails every check of the run. A firmware may reset itself once its
record is complete.

## What is new

A run now has 9 to 11 lives. Besides level 1's faults the bench can:

- dispatch a job that recurses until it overflows its stack (the given code writes a `DEPTH` line a
  level; the kernel's stack check reports the overflow when the job sleeps);
- dispatch a job that never returns;
- dispatch a job that runs for a while, locks interrupts and then never returns;
- cut the power in the middle of a record's writing: after some words of it, every later write is
  dropped and the board resets about 40 us later.

The job ids are now numbers from 10 to 99, told only by `sw_job_begin(job)` and `sw_job_end(job)`,
which the worker that runs a job calls around it. The workers are time sliced and more than one can
run a job at once.

## The new requirements

| # | Requirement | Limit | Where the number comes from | Check |
|---|---|---|---|---|
| R9 | A stack overflow leaves a record of kind 3 naming the job on the overflowing worker (pc, lr, code and context are all 0), and the pump is off | the pump off within 3000 us after the last `DEPTH` line; the record is due before the reset | a tick of sleep and the handler are at most 1150 us | `overflow` |
| R10 | A job that does not return is recorded as kind 4 with its id (pc, lr, code and context are all 0), and the pump is off | 100 ms after the job starts, with 2 ms allowed for the grain of the clock | a 500 us tick; leave room, the clock's grain can make a timer expire early | `supervision` |
| R11 | No healthy job is taken for hung | a healthy job ends within 40 ms | the bench draws none longer than 36 ms | `supervision` |
| R12 | After a cut, the next boot reports the newest complete record of the store: the one before the torn one, or the silent record if one is owed for the job that was running. The torn slot is used by the next record, which may be that one | exact | the check value | `cut` |
| R13 | A job that dies silently is named at the next boot (below) | before the boot report, which is due 20 ms after the reset | | `silent-death` |

The 3000 us of R9 and the 100 ms of R10 are for the pump. The record alone takes about 4.7 ms to
write (nine words of 523 us) and has until the reset. A record names the id given to `sw_job_begin`, not the worker's
number 1 to 3.

## The silent death

1. A job may lock interrupts and never return: nothing can be recorded in that life, and the board
   is reset as usual.
2. At boot, if a job had begun and not ended in the life before, and that life left no valid record
   newer than the job's beginning, write one record of kind 5 (silent) that names the job (pc, lr,
   code and context are all 0) with the next sequence number into the slot `sw_next_slot` gives, before the
   boot report, which carries it.
3. It holds the pump off until the acknowledgement, like any record.
4. Words 64..127 of the store are yours; what you keep there to know this is your design.
5. At a silent death and at a power cut no other job is in progress: with two unfinished jobs nobody
   could tell which one died.
6. A dying job's time limits count from where its body starts, after `sw_job_begin` returns.

A cut in the middle of a dying job's record owes one too:

```
job 42 begins and never returns -> you write record 8 -> the power is cut after some words
next boot: record 8 is torn, so job 42 left no valid record
           -> write its silent record (kind 5, job 42), then send the boot report, which carries it
```

What you keep in the store while a job runs costs time there (a write is about 523 us), and the
limits of a dying job count only from where its body starts.

## The checks

Level 1's checks, with level 1's limits, and:

| Check | Weight | Judged from |
|---|---:|---|
| `build`, `host-tests`, `trusted-inputs` | 1 each | as level 1 |
| `record-written`, `record-content`, `ring-sequence`, `boot-report`, `safe-state`, `restart-hold` | 3 each | as level 1 |
| `quiet-life`, `run-completes` | 2, 1 | as level 1 |
| `overflow` | 3 | the pump writes, the depth lines and the store |
| `supervision` | 3 | the pump writes and the store |
| `cut` | 3 | the report and the store after the cut |
| `silent-death` | 3 | the store and the report at the boot after the death |

The record's kinds are now 1 illegal instruction, 2 panic, 3 stack overflow, 4 job never returned,
5 silent. A silent death's record for job 42 with number 8 is
`53574154 00000008 00000005 00000000 00000000 00000000 0000002A 00000000 04079C1A`.

**Read the checks in this order** when several fail: `build`, `host-tests`, `run-completes`,
`record-written`, `record-content`, `ring-sequence`, `boot-report`, `safe-state`, `restart-hold`,
`quiet-life`, then `overflow`, `supervision`, `cut`, `silent-death`. `trusted-inputs` fails only if
something your build did changed a file of the grader.

**The processor budget.** A run has a limit of processor time: firmware that never sleeps fails
`run-completes`. A run stopped by its processor budget fails only when it had done less than half of its
planned time; from half on the lab repeats it and nobody is blamed. A run also ends at once, and fails,
when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## The log: `bench.log`

Each line is `<time in us> <kind> ...`, by the bench's clock.

| Line | Meaning |
|---|---|
| `MODEL` | the first line: the run's level and watchdog time |
| `BOOT n`, `RESET n` | life n begins and ends |
| `INJECT n kind=... job= code= pc= lr_lo= lr_hi=` | the fault of life n, with what the record must hold |
| `QUIET n` | life n is healthy |
| `PUMP v` | the pump was written |
| `FRAME bb` | one byte of a boot report |
| `STORE i v` | a store word was programmed |
| `ACK n` | the acknowledgement was raised |
| `DEPTH n d` | the recursing job reached level d |
| `CUT n words=` | the power was cut after that many words |
| `BODY n w` | the dying job's body started: its time limits count from here |
| `SELFRESET` | the firmware reset itself |
| `REREAD` | a register only the given code may read was read again |
| `STAMP`, `END` | the bench's clock every 100 ms, and the end |

A failing check names the life, the kind of death, what was measured, the limit and the time to
look for in the log. `store.txt` holds the 128 words as hex, one line per reset.

## What this twin cannot see

This emulator has no working memory-protection guard here: a board with an MPU would trap a stack
overflow earlier. A null pointer write, a divide by zero and an unaligned access do not fault here
either (they do on a board), and a jump to unmapped memory ends the run instead of reaching your
handler, so the lab uses none of them. A second fault inside your handler is not escalated as a real core would. Stack depth, power and a
real watchdog peripheral are not graded.

## Running it

`./run.sh run --rm -e SW_SEED=1 digital-twin` with `LAB_LEVEL=2` (or Run in the IDE) builds, tests
and flies one run at seed 1; `bench.log` and `store.txt` land in `output/`.

**Where to start:** the hooks and the jobs' ids; then the overflow; then the job that does not
return; then check a run with a cut; then the silent death.

# QuietTick: notes for the instructor

## Two levels

| Level | Starter | Typed lines to the reference | Subject |
|---|---|---:|---|
| 1 | stubs | 92 | block on wake sources, keep an absolute grid, count, answer |
| 2 | level 1's solution | 10 | tick off, period change without losing a read, cost of a pulse |

Level 2 is small. If it is used in one session with level 1, expect a student with a good level 1
design to finish it in minutes; the period change is what takes the time.

## Expected pitfalls

| Seen as | Cause |
|---|---|
| `idle-cost` with a `CUT` line, then nearly everything red | a loop that polls or yields; the bench stopped the processor |
| `temp-grid`, more and more late | `k_sleep(period)` after the read: a tick is added each period |
| `pulse-count` low | the interrupt adds 1 instead of the value of the register |
| `answer-deadline` | a flag looked at between sleeps |
| `idle-cost` at level 2, about 307 000 | the tick was left on |
| `period-change` | the new grid counted from the command, not from the next old instant |

## Accepted, though not what the reference does

- A `k_timer` restarted with a relative period from the woken thread
  ([`timer_restarted_relative`](../reference/alternatives-l1/timer_restarted_relative/src/app.c)):
  the kernel takes the added tick off, the grid holds and every check passes. It looks like the
  drifting relative sleep and is not.
- A `k_event` with the grid as its timeout, answering from the interrupt, everything on the system
  work queue, a thread per source, `k_poll` over semaphores (`reference/alternatives-l*/`).
- A print for every pulse (about 3000 instructions for 60 bytes) passes `pulse-cost`.

## A tickless firmware that wakes too often loses time

At level 2 a firmware that wakes about every millisecond (a 1 ms sleep in a loop) also fails
`temp-grid` and `period-change`: on the twin, with the tick off, the kernel's clock then falls behind
the bench's by about 400 us a second. `idle-cost` is the cause to fix; the report's reading order
names it first.

## The empty loop

A firmware that works from interrupts and leaves `main` in `for (;;);` passes level 1: the emulator
does not count a branch to itself. The statement says so. To a student who asks "it passes, so is it
fine?": no. On a real board that loop keeps the core running at full power for the whole life of the
battery; the twin's instruction count simply cannot show it. A thread with nothing to do blocks. Look
for it when reading the code of a passing solution.

## Grading

The grade is one drawn seed. A void evaluation judged nothing and may be run again. A second void run
of the same firmware should be looked at. `host-tests` weighs one point and can be forged by code in
the same process; every area it covers has a run check. `QT_RUN_ANYWAY=1` is for matrix rows only.

The lab catches every wrong firmware of SPEC section 6 by its named check at seeds 1 and 2
(`qt04-matrix-*`); none is known that is caught on some seeds only. What a seed decides is which other
checks fail with it (`sometimes=` in `trusted/mutations/EXPECTED`).

A student's own run (seed 1) is not the graded one; a solution fitted to seed 1 (hard-coded period,
nonces or times) fails on a drawn seed.

## Timing

Estimates, not measured with people: level 1 90 minutes for an intermediate student, level 2 30.

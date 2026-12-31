# QuietTick: notes for the instructor

## Two levels

| Level | Starter | Typed lines to the reference | Subject |
|---|---|---:|---|
| 1 | stubs | 92 | block on wake sources, keep an absolute grid, count, answer |
| 2 | level 1's solution | 70 | tick off, period change without losing a read, cost of a pulse, deferred answer window |

Level 2 now teaches the deferred answer: a command-3 request carries `t` in ms and its answer's
first byte must lie in `[tr + t, tr + t + 1600 us]`, with two requests possibly pending at once
and everything else still running. A student will choose between two designs: a sorted queue of
pending answers with one timer armed to the earliest of the grid instant and the earliest due
(the reference), or one delayable work item or relative timer per pending answer
(`defer_relative_work`, 67 typed lines, the short way). `defer_one_tick_pad` (one tick of pad
instead of two) is also accepted; its answer lands about 285 us after `t`. The persona session
before qt06 passed level 2 in 3 to 12 minutes with 10 to 26 typed lines; the next round measures
the new subject.

## Expected pitfalls

| Seen as | Cause |
|---|---|
| `idle-cost` with a `CUT` line, then nearly everything red | a loop that polls or yields; the bench stopped the processor |
| `run-completes` naming an address | the code jumped to an address where the chip has neither RAM nor flash (`jump_to_nowhere`) |
| `temp-grid`, more and more late | `k_sleep(period)` after the read: a tick is added each period |
| `pulse-count` low | the interrupt adds 1 instead of the value of the register |
| `answer-deadline` | a flag looked at between sleeps |
| `idle-cost` at level 2, about 307 000 | the tick was left on |
| `period-change` | the new grid counted from the command, not from the next old instant |
| `deferred-deadline` early | the answer is sent before `tr + t` (answered at once, or no tick of pad) |
| `deferred-deadline` late | a poll or sleep loop holds the answer past `tr + t + 1600 us` |
| `idle-cost` and `deferred-deadline` | a `k_msleep(1)` poll while an answer is pending |

## Accepted, though not what the reference does

- A `k_timer` restarted with a relative period from the woken thread
  ([`timer_restarted_relative`](../reference/alternatives-l1/timer_restarted_relative/src/app.c)):
  the kernel takes the added tick off, the grid holds and every check passes. It looks like the
  drifting relative sleep and is not.
- A `k_event` with the grid as its timeout, answering from the interrupt, everything on the system
  work queue, a thread per source, `k_poll` over semaphores (`reference/alternatives-l*/`).
- At level 2 the deferred answer is accepted in each of those styles, and in two more:
  `defer_relative_work` (one delayable work item per pending answer with a delay relative to the
  parse) and `defer_one_tick_pad` (the reference with one tick of pad instead of two).
- A print for every pulse (about 3000 instructions for 60 bytes) passes `pulse-cost`.

## A tickless firmware that wakes too often loses time

At level 2 a firmware that wakes about every millisecond (a 1 ms sleep in a loop) also fails
`temp-grid` and `period-change`: on the twin, with the tick off, the kernel's clock then falls behind
the bench's by about 400 us a second. `idle-cost` is the cause to fix; the report's reading order
names it first.

## The deferred answer

At level 2 a request with command 3 asks for its report `t` ms later. Its answer's first byte
must lie from `tr + t` to `tr + t + 1600 us`; the early side is exact. The tick is 500 us, a
request's last byte falls anywhere in a tick, and a timeout to tick N fires when tick N begins.
The statement gives those facts and not the pad recipe; hint 7 is where the two-tick pad is.
A design with a `k_msleep(1)` loop while an answer is pending is caught by `deferred-deadline`
(late by the parse wake) and about half the seeds by `idle-cost`.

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

The lab catches every wrong firmware of SPEC section 6 and L2-SUBJECT section 3 by its named
check at seeds 1 and 2 (`qt04-matrix-*`, `qt07-matrix-*`). One row fails one check on some seeds
only: `defer_poll_1ms` is caught on every seed by `deferred-deadline`, and by `idle-cost` only
where its `k_msleep(1)` poller spends more than 18 000 instructions a second in the quiet windows
(measured 17 211 to 20 280; EXPECTED `sometimes=idle-cost`, no class). What a seed decides for
the others is which extra checks fail with the named one (`sometimes=` in
`trusted/mutations/EXPECTED`).

A student's own run (seed 1) is not the graded one; a solution fitted to seed 1 (hard-coded period,
nonces or times) fails on a drawn seed.

## A loop that never sleeps, and the processor budget

The bench stops the processor itself: `MeterPeer.cs` reads the executed instructions every 100 ms and, above
2 000 000 in one interval (20 % of what the processor can do), writes `CUT` and halts it. A loop that polls,
with or without `k_yield()`, runs 9.9 million and is halted at 0.1 s. The busy limit of labkit, looked at every
3 s, could add nothing, so none is set; the shares are in `results.json` (reference 0.31 % at level 1 and
0.009 % at level 2).

The processor budget is 50 s at both levels, 3.1 and 3.8 times the dearest accepted run (16.2 and 13.3 s). A run
stopped there before half of its 30 virtual seconds fails; from half on it is void and may be run again.
The rows behind these numbers are in [MEASUREMENTS.md](MEASUREMENTS.md), steps 8 and 9.

## Timing

Estimates, not measured with people: level 1 90 minutes for an intermediate student, level 2 30.

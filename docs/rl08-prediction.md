# rl08 prediction

Written on 1 January 2027 before the first `lab build` of rl08 and not edited after it. Sources: `rl07-b` to `-e` (reference,
61 marks: 46.7 to 65.3 processor s), the contract's figures for an awake STM32F4 (about 3 processor s a virtual second for a
plain loop, about 25 for one that polls a device register) and for resets (over 100), and the rules of `labkit.completion` 1.14.0.

## Images

16 pace marks of 7.625 s instead of 61 of 2 s save about 7 s a run. `rail.log` of the reference does not change:
`cmp`-equal to `rl08pre-c` (`r1-s1`, `r2-s1`).

| A level | reference, processor s (least, median, most of seeds 1..20) | `look_1ms` (passes) | budget (3 x dearest accepted) | wall limit |
|---|---|---|---|---|
| 1 | 40, 47, 55 | 100 | 300 | 900 |
| 2 | 46, 53, 62 | 110 | 330 | 990 |

`look_1ms` is expected to pass: a look every 1.5 ms (k_msleep(1) rounds to 3 ticks of 500 us) is inside every limit.

## Starters, seeds 1..20

- Level 1: `host-tests` red, Renode does not start: 2 of 24 (`build`, `trusted-inputs`), every seed.
- Level 2: 10 of 30 (as recorded in `SPEC-DELTA-rl07.md`): fails `run-completes` (120 s cap), `answers`, `safety`, `cancel`;
  `points`, `release`, `debounce` not shown. About 90 processor s, asleep, every seed.

## Rows (seeds 1 and 2 a level)

Late moment: 20.0 s, inside slice 3 (15.25..22.875 s), in the second quarter of a level 1 run of 48.8..70 s and of a level 2 run of
60..77.8 s. Used by 20 s: about 5 s of boot and 20 x 0.8 = 20 s. A reference costs s1 about 10 and s2 about 6 processor s.

| Row | What the slices before cost | A virtual second of the loop | Where the budget (300/330) or a rule ends it | Rule of `completion.judge` | Verdict, failed checks, text |
|---|---|---|---|---|---|
| `never_sleeps` | none | 25 | first mark, 7.6 s, 190 s of processor | busy limit (share 1.0 > 0.6); if dearer than 40, budget first at under 8 s: less than half of the plan | fail `run-completes`: "kept the processor busy 100 %" |
| `poll_yield` | none | 40 to 60 | 5 to 8 virtual s, maybe the first mark | busy limit or less than half of the plan | fail `run-completes` |
| `idler` | none | 3 | first mark, 7.6 s, about 25 s | busy limit | fail `run-completes`, busy 100 % (the main thread's work is right) |
| `loop_late` | 16 s (two slices) and 4 s of the third | 3 | about 53.4 s (mark 7): share (53.4-20)/53.4 = 0.63; 16 + 4 + 33 x 3 = 120 s of processor, budget not reached | busy limit; if the bench gives up (three unanswered requests of 10 s) before 52 s the run completes and fails | fail `run-completes` (busy 63 %), or `answers` and more; never void |
| `reset_loop_late` | the same 20 s | 100 | (300-20)/100 = 2.8 s more: about 22.8 s of virtual time | `turned_dear`: the open stretch of about 284 s is over 5 x the dearest finished slice and over half of the budget | fail `run-completes`: "resets itself again and again" |
| `loop_counter` (as the brief says: `rl_now_us()`) | none | 3 | the clock does not move with interrupts locked and `CONFIG_TICKLESS_KERNEL=n` (the SysTick driver then reports no elapsed time), so the first look never ends: busy limit at the first mark, 7.6 s | busy limit | fail `run-completes`, busy 100 % |
| `loop_counter_tick` (the same with the SysTick counter read directly, the loop the row means) | none | 0.41 x 25 + 0.8 = 11 (7 ms of every 17 polling: share 0.41, under the limit) | 300/11 = 27 s of 57 | share at or under 0.6 and 27 s is over a quarter of the plan (14 s) | **void** ("the grading machine was busy"); would be a finding. A cost above 22 s a virtual second would end it under 14 s and fail it |

Level 2 rows do what level 1's do, with the later budget.

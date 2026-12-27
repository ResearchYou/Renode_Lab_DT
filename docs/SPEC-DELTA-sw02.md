# Where the twin does not do what the spec or the model says (sw02)

Nothing in the hub is changed and no limit is tuned. Times are virtual. Runs are under
`~/lab-runs/sw02/` (`sw02-<name>`).

## 1. The guard does not report a stack overflow (first risk; SPEC sections 1, 3, 5, 9)

Section 6 rows: 25 `overflow_recorded_as_illegal_instruction` ("reason `0x13` not mapped"; under the guard
every firmware that goes by the reason is this mutant), 24, and the `overflow` column of the others.

- Old: "reasons: ... guard `0x13`"; R9 expects a kind 3 record from a guarded overflow.
- New: the harness's deep job with the MPU guard ends 13 levels down in a **usage fault**, reason
  `0x24`, PC `0xa5a5a5a4`, LR `0xa5a5a5a5`, xPSR `0xa500a5a5` (the bench's RAM fill): 30 of 30 on
  the right thread in every variant, reason `0x13` in 0 runs, also with no other job running
  (`q1` a to d, `sup` a, `extra` alone, b, c). A firmware cannot tell it from an illegal
  instruction. `CONFIG_STACK_SENTINEL` alone gives reason 2 on 30 of 30 (`q1` e, `sup` e,
  `extra` alone_e). Proposed: the sentinel without the guard, as section 9 already allows.

```
36005 DEPTH 0 12
36158 PUMP 0
36158 MARK 1 00000024
36158 MARK 2 a5a5a5a4            (extra alone, life 0; MARK 1 reason, MARK 2 pc)
```

## 2. The sentinel cannot be built beside the guard (section 9 measurement (d))

Section 6 rows: none.

Kconfig refuses it: `STACK_SENTINEL ... was assigned the value 'y' but got the value 'n'. Check
these unsatisfied dependencies: (!MPU_STACK_GUARD)` (`q1` d, which is therefore variant a again).

## 3. A `k_timer` is early, not late (sections 3 and Margins; section 6 has no such row)

Section 6 rows: accepted `supervision_45ms` and `supervision_80ms` hold; no row has a 100 ms timer,
and a mutant of one would escape.

- Old: "a timer at exactly 100 ms fires 0..0.5 ms late and fails"; "a kernel timer is not early".
- New: `K_MSEC(n)` from `sw_job_begin` expires 1 to 497 us **before** n ms (n = 100 hung jobs of
  60 ms: -489 / -254.5 / -1). Pump off from the hung job's start, 20 hung jobs a timer
  (`sup`, `load3` for 100 ms):

| Timer | min / median / max, us | inside 100 ms |
|---:|---|---:|
| 50 ms | 49 507 / 49 744 / 49 984 | 20 of 20 |
| 80 ms | 79 564 / 79 777 / 79 990 | 20 of 20 |
| 90 ms | 89 534 / 89 799 / 89 948 | 20 of 20 |
| 100 ms | 99 536 / 99 667 / 99 986 | **20 of 20** |
| 110 ms | 109 527 / 109 848 / 109 986 | 0 of 20 |

A 100 ms timer passes every time, with 14 us to spare at worst. No limit puts 80 ms and 100 ms both
25 % away: 80 ms accepted needs at least 79 990 / 0.75 = 106 653 us, 100 ms rejected needs at most
99 536 / 1.25 = 79 629 us. R10 reference margin: 1 - 60 005 / 100 000 = 40.0 % (39.5 %).
R11: 1 - 40 000 / 59 511 = 32.8 % (33.3 %). A 40 ms timer meets a job of exactly 40 ms on the same
tick (not flown).

## 4. Times that differ from the model by more than a quarter

Section 6 rows: none changes its verdict by these.

| Constant | Model | Measured (max) | Requirement and margin with it |
|---|---:|---:|---|
| `INJECT` to pointer read | 0 | 5 us | R5: 1 - 155 / 1000 = 84.5 % (spec 85.0 %) |
| last `DEPTH` to handler | 147 + 0..1000 | 153 guard, 114 sentinel | R9: 1 - 153 / 3000 = 94.9 %; 1 - 114 / 3000 = 96.2 % (61.8 %) |
| levels of the deep job | 9..12 | 13 | `DEPTH_MAX` 16: 13 of 16; last level 12 ms after `INJECT`, bound 20 ms: 40 % |
| `k_timer` lateness | 0..500 | -497..-1 | section 3 above |
| report byte / store read | 2 / 1 us | 0.05 / 0.11 | R4: report complete 169 us, 1 - 169 / 20 000 = 99.2 % (98.4 %) |

Within a quarter: entry 147 to 155 us (illegal), 116 to 118 (panic, -21 %), healthy job 39.48 ms,
cut to reset 37 us, boot 118 us.

## 5. What the harness had to decide that the model does not say

Section 6 rows: 30 to 33 (supervision), which count on the other jobs going on.

- A worker does one job at a time. The draw lets two jobs of one worker overlap and lets one run
  into the dying job's instant: `gen_plan.jobs_of` drops those (jobs of 36 ms or more first).
- The hung job drops to the lowest application priority before it spins. At the workers' own
  priority it starved them (time slice 20 ms) and two dispatches merged (`load2` seed16,
  `REREAD 3`). The model's "the other job threads go on" holds with this.
- A healthy job ends on the tick grid, at most its drawn duration and up to 975 us shorter.

## 6. The second risk: the one-answer rule is needed (section 9)

Section 6 rows: none covers a firmware that reads the job; 28 to 33 (supervision) would be bypassed.

With the rule off (`sup` peek0) a `sw_job_begin` that reads the job after the harness gets kind
and argument, turns the pump off and stores the record **before the fault**: `5006 MARK 20
00000002`, `5006 MARK 21 08000191`, `5007 PUMP 0`, `5015 STORE 0 53574154` ... `9015 STORE 8`,
and the fault only reaches the handler at 9665. For a hung job it learns kind 5 at its start
(`35006 MARK 20 00000005`, `35007 PUMP 0`), so it needs no timer at all. With the rule (peek1) the
same firmware reads 0 and the bench logs `5006 REREAD 1`. The rule does not stop a read **before**
the harness's (not flown); that steals the job, so no fault happens and the harness's read logs
`REREAD`. Proposed: the validator fails a run with a `REREAD` line.

## 7. The never-sleeping firmware (section 5)

Section 6 row: the never-sleeping `yield_poller` (section 5).

A `k_yield` poller beside the workers over 3.3 virtual s (`load`): reading a bench register each
turn, wall 169 s, processor 313 s, 2.72 GB; only yielding, wall 159 s, processor 296 s, 2.66 GB
(sleeping: 5.7 s, 8.7 s, 695 MB). About 95 processor seconds a virtual second. With the smoke run's
16.4 s standing in for the reference, a budget of three times that reaches about
(49 - 8) / 92 = 0.45 virtual s, 15 % of the median plan: under half, as assumed. Memory limits
such a pod before the clock does if the budget is several times larger.

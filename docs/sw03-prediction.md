# sw03: predictions (committed before any other change and before any pod)

## Q1: worst value of each timed quantity, 40 seeds a level (us)

| Quantity | Limit | L1 worst | L2 worst |
|---|---:|---:|---:|
| boot report complete after reset | 20 000 | 200 | 210 |
| pump off, instruction fault or panic | 1 000 | 158 | 160 |
| pump off, overflow (from the last `DEPTH`) | 3 000 | - | 116 |
| pump off, hung job (from its start), 60 ms timer | 102 000 | - | 60 010 |
| pump on after reset | 20 000 | 200 | 210 |
| pump on after the acknowledgement | 20 000 | 505 | 505 |
| record complete after the fault (limit: least watchdog 120 000) | 120 000 | 4 700 | 64 600 |
| longest healthy job (limit: the 60 ms supervision) | 60 000 | - | 36 000 |

Both references pass every check on 40 of 40 seeds a level.

## Q2: supervision time, seeds 1..10, level 2

| Variant | `supervision` | worst pump-off from the hung job's start, us |
|---|---|---:|
| 100 ms, pump first | pass 10/10 | 99 999 |
| 100 ms, record first | fail 10/10 | 104 500 |
| 110 ms | fail 10/10 | 110 000 |
| 40 ms | pass 10/10 | 40 000 |
| 30 ms | fail 10/10 (a healthy job of 31 ms or more each life) | 30 000 |

Every verdict is the same on all ten seeds.

## Q3: self reset, seeds 1 and 2

- `self_reset_after_record`: every check passes. A crash life has: `PUMP 0`, nine `STORE`, `SELFRESET`,
  about 170 us later 39 `FRAME` bytes and `PUMP 0`, no `PUMP 1`.
- `self_reset_before_record`: every check fails except `run-completes` (no record; the second boot
  turns the pump on).

## Q4: words after which the drawn cut fell, 40 level 2 seeds

2: 7, 3: 7, 4: 6, 5: 7, 6: 6, 7: 7. The next boot reports the previous newest record on 40 of 40.

## Q5: typed lines (pace.py)

| File | L1 (from stubs) | L2 (from the L1 reference and stubs) |
|---|---:|---:|
| `src/watch_pure.c` | 60 | 0 |
| `src/watch.c` | 75 | 65 |
| total | 135 | 65 |

## Section 6 rows whose verdict changes under D1 to D6

None of the 33 mutants or 9 alternatives changes its verdict. `supervision_30ms` stays caught, now by the
guaranteed long job of 32..36 ms. A 100 ms timer (no row before) is now accepted. New rows:
`supervision_100ms`, `supervision_40ms`, `self_reset_after_record` pass; `supervision_100ms_record_first`,
`supervision_110ms`, `self_reset_before_record`, `job_register_read_by_the_firmware` are caught on every
seed; `supervision_30ms` on every seed.

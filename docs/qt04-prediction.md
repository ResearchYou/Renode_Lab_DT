# qt04: what step 5 is expected to show (written before any other change)

## Rows of SPEC section 6 that the twin will not treat as the model says

| Row | Expectation |
|---|---|
| all rows that fail by a CUT (`yield_poller`, `polled_flag`) | as the model says for `yield_poller`; `polled_flag` is not a model row, predicted like `yield_poller` |
| `count_once_per_interrupt` | caught at both levels and both seeds once D1's pulses of one instant exist (without them: not, qt03) |
| `msleep1_poller`, `uart_polled_by_timer`, `flag_then_fixed_sleep`, `flag_checked_every_1ms` | named check fails; the other failed checks may differ from the model's by where a poll falls (most likely `temp-grid` of the flag rows) |
| `main_parks_in_empty_loop` (L2) | least certain: the model's 30 800/s rests on one smoke run; with the reference's work inside interrupts it may land differently, still over 18 000 |
| `pulse_counted_twice` | written as a drain loop that counts its rounds; the empty second read shows as `PRD n=0` |
| level 2 rows of the period command | the named check fails; `temp-grid` with them on some seeds only |
| every other row | as the model says |

## Numbers

| | Level 1 | Level 2 |
|---|---|---|
| smallest margin of the reference after D1 | about 48 % (idle) | about 72 % (a read one tick late) |
| processor seconds of the reference after D1 | 10 to 11.5 | 7.5 to 8.2 |
| on-target mutant | `nonce_ignored_on_target`: host suite passes, `answers` fails | `change_loses_a_point_on_target`: host suite passes, `period-change` fails |

# SteadyCut mutant patches

Each patch is on the level's reference (`reference/firmware-l<N>/src/`), in the two student
files `sc_pure.c` and `steadycut.c`; `cd <scratch>/src && git apply --check <patch>` applies it.
One line per row: the option of the host model (`trusted/model/motor.py`, `WRONG`/`NOTHING`),
what the C change is, and whether the graded host suite (`trusted/native/suite.py`) sees it.

## Level 1 (`l1/`)

- `table_one_wrong`: model `table_wrong` -> `sc_pure.c` table[3] is `{0, 1}` for code 3; host suite sees it (14 of 16, commutate 3).
- `invalid_codes_driven`: model `drive_invalid`+`ignore_hall` -> `sc_pure.c` `sc_commutate` returns the pair `(0, 1)` for codes 0 and 7; host suite sees it (14 of 16, commutate 0 and 7).
- `reverse_equals_forward`: model `rev_is_fwd` -> `steadycut.c` `drive` commutates with direction `1`; host suite does not see it (16 of 16).
- `commutation_polled_1ms`: model `poll_comm` -> `steadycut.c` `on_hall` records the edge period and does not drive; the 1 ms tick drives; host suite does not see it (16 of 16).
- `count_per_1ms_window`: model `speed: count1` -> `steadycut.c` counts Hall edges per 1 ms tick (`edges - window_edges) * 5000`) instead of `sc_rpm(edge_period, ...)`; host suite does not see it (16 of 16).
- `unit_wrong_by_pole_pairs`: model `unit_pp` -> `sc_pure.c` `sc_rpm` multiplies by `PP` (2); host suite sees it (13 of 16, the three rpm cases).
- `no_duty_clamp`: model `noclamp` -> `steadycut.c` speed law ignores the clamp when the raw duty is outside 0..1000 (keeps the previous `want`); host suite does not see it (16 of 16).
- `integrator_not_held`: model `no_antiwindup` -> `sc_pure.c` `sc_pi_step` always integrates, ignoring `hold`; host suite sees it (15 of 16, held keeps the integral).
- `start_before_command`: model `start_before` -> `steadycut.c` starts `running` at duty 250 before the old bridge-off wait; host suite does not see it (16 of 16).
- `bridge_on_after_stop`: model `on_after_stop` -> `steadycut.c` command 0 sets the target to 0 and does not call `stop()`; host suite does not see it (16 of 16).
- `constant_duty`: model `const_duty` -> `steadycut.c` starts at duty 400 and the tick keeps duty 400 without the speed law; host suite does not see it (16 of 16).
- `speed_law_in_handler`: model `isr_speed` -> `steadycut.c` runs `speed_law` in `on_hall` and skips the tick's call when an edge is under 1 ms old; host suite does not see it (16 of 16).
- `commands_read_every_100ms`: model `cmd_every: 100` -> `steadycut.c` reads a new command only on every 100th tick; host suite does not see it (16 of 16).
- `never_sleeps`: model `NOTHING.never_sleeps` -> `steadycut.c` `sc_app` spins on `sc_command` and never starts the timer; host suite does not see it (16 of 16).

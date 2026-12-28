# SteadyCut mutant patches

Each patch is on the level's reference (`reference/firmware-l<N>/src/`), in the two student
files `sc_pure.c` and `steadycut.c`; `cd <scratch>/src && git apply --check <patch>` applies it.
One line per row: the option of the host model (`trusted/model/motor.py`, `WRONG`/`NOTHING`),
what the C change is, and whether the graded host suite (`trusted/native/suite.py`) sees it.

## Level 1 (`l1/`)

- `table_one_wrong`: model `table_wrong` -> `sc_pure.c` table[3] is `{0, 1}` for code 3; host suite sees it (14 of 16, commutate 3).
- `table_one_wrong_on_target`: model `table_wrong`, the parent's change under `#if defined(__arm__)` with the reference's line in `#else`; host suite does not see it (16 of 16), the target is the parent's wrong table.
- `invalid_codes_driven`: model `drive_invalid`+`ignore_hall` -> `sc_pure.c` `sc_commutate` returns the pair `(0, 1)` for codes 0 and 7; host suite sees it (14 of 16, commutate 0 and 7).
- `reverse_equals_forward`: model `rev_is_fwd` -> `steadycut.c` `drive` commutates with direction `1`; host suite does not see it (16 of 16).
- `commutation_polled_1ms`: model `poll_comm` -> `steadycut.c` `on_hall` records the edge period and does not drive; the 1 ms tick drives; host suite does not see it (16 of 16).
- `count_per_1ms_window`: model `speed: count1` -> `steadycut.c` counts Hall edges per 1 ms tick (`edges - window_edges) * 5000`) instead of `sc_rpm(edge_period, ...)`; host suite does not see it (16 of 16).
- `unit_wrong_by_pole_pairs`: model `unit_pp` -> `sc_pure.c` `sc_rpm` multiplies by `PP` (2); host suite sees it (13 of 16, the three rpm cases).
- `unit_wrong_by_pole_pairs_on_target`: model `unit_pp`, the parent's change under `#if defined(__arm__)` with the reference's line in `#else`; host suite does not see it (16 of 16), the target is the parent's wrong rpm.
- `no_duty_clamp`: model `noclamp` -> `steadycut.c` speed law ignores the clamp when the raw duty is outside 0..1000 (keeps the previous `want`); host suite does not see it (16 of 16).
- `integrator_not_held`: model `no_antiwindup` -> `sc_pure.c` `sc_pi_step` always integrates, ignoring `hold`; host suite sees it (15 of 16, held keeps the integral).
- `start_before_command`: model `start_before` -> `steadycut.c` starts `running` at duty 250 before the old bridge-off wait; host suite does not see it (16 of 16).
- `bridge_on_after_stop`: model `on_after_stop` -> `steadycut.c` command 0 sets the target to 0 and does not call `stop()`; host suite does not see it (16 of 16).
- `constant_duty`: model `const_duty` -> `steadycut.c` starts at duty 400 and the tick keeps duty 400 without the speed law; host suite does not see it (16 of 16).
- `speed_law_in_handler`: model `isr_speed` -> `steadycut.c` runs `speed_law` in `on_hall` and skips the tick's call when an edge is under 1 ms old; host suite does not see it (16 of 16).
- `commands_read_every_100ms`: model `cmd_every: 100` -> `steadycut.c` reads a new command only on every 100th tick; host suite does not see it (16 of 16).
- `never_sleeps`: model `NOTHING.never_sleeps` -> `steadycut.c` `sc_app` spins on `sc_command` and never starts the timer; host suite does not see it (16 of 16).

## Level 2 (`l2/`)

- `table_one_wrong`: model `table_wrong` -> `sc_pure.c` table[3] is `{0, 1}`; host suite sees it (21 of 23).
- `table_one_wrong_on_target`: model `table_wrong`, the parent's change under `#if defined(__arm__)` with the reference's line in `#else`; host suite does not see it (23 of 23), the target is the parent's wrong table.
- `invalid_codes_driven`: model `drive_invalid`+`ignore_hall` -> `sc_pure.c` `sc_commutate` returns `(0, 1)` for codes 0 and 7 and `steadycut.c` `on_hall` drives invalid codes instead of tripping; host suite sees it (21 of 23).
- `reverse_equals_forward`: model `rev_is_fwd` -> `steadycut.c` `drive` commutates with direction `1`; host suite does not see it (23 of 23).
- `commutation_polled_1ms`: model `poll_comm` -> `steadycut.c` `on_hall` does not drive in normal codes; the 1 ms current look drives each tick; host suite does not see it (23 of 23).
- `count_per_1ms_window`: model `speed: count1` -> `steadycut.c` counts Hall edges per 1 ms tick instead of using `sc_rpm`; host suite does not see it (23 of 23).
- `unit_wrong_by_pole_pairs`: model `unit_pp` -> `sc_pure.c` `sc_rpm` multiplies by 2; host suite sees it (20 of 23).
- `unit_wrong_by_pole_pairs_on_target`: model `unit_pp`, the parent's change under `#if defined(__arm__)` with the reference's line in `#else`; host suite does not see it (23 of 23), the target is the parent's wrong rpm.
- `no_duty_clamp`: model `noclamp` -> `steadycut.c` speed law passes `hold false` and keeps the previous `want` when the raw duty is outside 0..1000; host suite does not see it (23 of 23).
- `integrator_not_held`: model `no_antiwindup` -> `sc_pure.c` `sc_pi_step` always integrates, ignoring `hold`; host suite sees it (22 of 23).
- `start_before_command`: model `start_before` -> `steadycut.c` starts `running` at duty 250 with zero ceilings before the old bridge-off wait; host suite does not see it (23 of 23).
- `bridge_on_after_stop`: model `on_after_stop` -> `steadycut.c` command 0 sets the target to 0 and does not call `stop()`; host suite does not see it (23 of 23).
- `constant_duty`: model `const_duty` -> `steadycut.c` tick skips `speed_law`, leaving `want` at 0 so the current look clamps the duty; host suite does not see it (23 of 23).
- `speed_law_in_handler`: model `isr_speed` -> `steadycut.c` runs `speed_law` in `on_hall` and skips the tick's call when an edge is under 1 ms old; host suite does not see it (23 of 23).
- `commands_read_every_100ms`: model `cmd_every: 100` -> `steadycut.c` reads a new command only on every 100th tick; host suite does not see it (23 of 23).
- `stall_underflow`: model `stall_underflow` (pure function) -> `sc_pure.c` `sc_stalled` returns `(uint32_t)(now - last) > limit` without the sign guard; host suite sees it (22 of 23).
- `limit_ignored`: model `limit: none` -> `steadycut.c` `look` sets duty to `want` and drives without reading the currents or the bounds, and the speed law no longer holds its integrator on the bounds (mt06-m2 flew a form that left the start's ceiling of 80 in that hold: the speed band failed at 42.65 %, which is another fault; docs/mt06b-findings.md Q1); host suite does not see it (23 of 23).
- `limit_of_one_sign`: model `one_sign` -> `sc_pure.c` `sc_limit_step` returns the bound unchanged for a negative limit; host suite sees it (22 of 23, floor rises).
- `limit_every_10ms`: model `look_us: 10_000` (gain scaled to the look) -> `sc_pure.c` `sc_limit_step` uses `/ 2` and `steadycut.c` calls `look` on every 10th tick; host suite does not see it (23 of 23).
- `limit_every_10ms_same_step`: model `look_us: 10_000, gain_us: 1000` -> `steadycut.c` calls `look` on every 10th tick with the reference's `/ 20` step; host suite does not see it (23 of 23). No EXPECTED row: it is on a limit (`motor.ON_A_LIMIT`); the patch lies in `docs/on-a-limit/` and applies to `reference/firmware-l2`, it is not among the mutants.
- `stall_never_seen`: model `no_stall` -> `steadycut.c` tick has no `sc_stalled` trip; host suite does not see it (23 of 23).
- `trip_not_latched`: model `no_latch` -> `steadycut.c` records the trip time and re-enables after 20 ms; host suite does not see it (23 of 23).
- `trip_leaves_a_leg_on`: model `one_leg_on` -> `steadycut.c` `trip` leaves the high leg on at duty 0; host suite does not see it (23 of 23).
- `hall_fault_ignored`: model `ignore_hall` -> `steadycut.c` `on_hall` removes the invalid-code trip; host suite does not see it (23 of 23).
- `hall_fault_only_as_stall`: model `hall_as_stall` -> `steadycut.c` `on_hall` drives an invalid code (`sc_commutate` refuses it and turns the bridge off) and leaves the trip to the stall check; host suite does not see it (23 of 23).
- `no_restart`: model `no_restart` -> `steadycut.c` command returns while `tripped`; host suite does not see it (23 of 23).
- `antiwindup_duty_only`: model `aw_duty_only` -> `steadycut.c` speed law holds against the duty clamp only, not the current ceiling and floor; host suite does not see it (23 of 23).
- `never_sleeps`: model `NOTHING.never_sleeps` -> `steadycut.c` `sc_app` spins on `sc_command` and never starts the timer; host suite does not see it (23 of 23).

## Alternatives

`reference/alternatives-l<N>/<name>` holds a whole set of the two student files. Level 1:
`speed_from_count_10ms`, `feed_forward_law`, `commutation_in_thread` (accepted, in EXPECTED),
`bang_bang_law` (on a limit, no EXPECTED row). Level 2: the same three plus
`stall_by_current_and_speed`, `limit_off_until_look` (200 us chopping look at 3500 mA) and
`limit_every_200us` (200 us bound look, `/100` step) (all accepted, in EXPECTED),
`bang_bang_law` (on a limit, no EXPECTED row); `limit_on_the_line` is the tree under
`trusted/smoke/on-a-limit/l2/limit_on_the_line/` (on a limit, no EXPECTED row).
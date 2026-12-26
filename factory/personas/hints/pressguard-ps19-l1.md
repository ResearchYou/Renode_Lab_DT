# Hint ladder: PressGuard, level 1

Converted from `docs/hints.md` at 9e7d4cee: hint 1, the hints that file lists for level 1 (11, 12, 16, 17, 18, 19) and hint 24, the same texts, numbered again.

## Hint 1: run the starter and the sample suite, read what fails

Run the untouched starter and the sample suite with `cd /workspace/firmware/tests && make && ./test_sample`. Read every `FAIL` line and the last `SUMMARY` line. Then read `firmware/include/pressguard.h` and the eight headers in `firmware/src/`. Only the modules listed in "Your TODOs" are open, one TODO each; the others are complete. The sample failures tell you which contract is still missing.

## Hint 2: the two-hand start window

In `firmware/src/twohand.c`, `pg_twohand_update` first records the current left and right button states. If both are pressed together with no prior single press in this attempt, the start is immediate. If one button went down first, remember `first_ms` and `activated`; when the second joins, the start succeeds only while the elapsed time is at most `PG_TWOHAND_MS` (500 ms). 499 ms must start and 501 ms must not.

## Hint 3: holding, releasing and anti-tie-down

In `firmware/src/twohand.c`, `pg_twohand_held` is true only while both buttons are pressed and part of the current valid start; losing either button calls the stop path. `pg_twohand_stop` clears the start and latches `need_release`, so a button that is still held across a stop cannot start another stroke. `pg_twohand_released` is true only when both buttons are up, and that is what clears the need-release condition. `pg_twohand_update` returns true only on the edge of a valid start, not on every scan while held.

## Hint 4: valve feedback normal and fault cases

In `firmware/src/valvemon.c`, `pg_valvemon_update` compares the valve command bit with the spool switch bit: the switch should be on when the command is off, and off when the command is on. A command change restarts the 30 ms window. If the switch still disagrees after more than `PG_VALVE_LIMIT_MS` (30 ms), set `fault_latched` and remember the time; 29 ms is still inside the transition. Once latched, the fault stays until reset.

## Hint 5: valve fault reset condition

In `firmware/src/valvemon.c`, `pg_valvemon_reset_edge` clears a latched fault only on the reset edge and only if the switch now agrees with the command. `pg_valvemon_init` must clear all fields, including `initialized`, `prev_cmd` and `fault_latched`. Remember that the scan feeds this function the output bit it actually sent and this channel's own spool switch (`VALVE_A_CLOSED` for A, `VALVE_B_CLOSED` for B).

## Hint 6: building and receiving XSTATE

In `firmware/src/crossmon.c`, `pg_crossmon_init` sets `tx_conn` to this channel's sending direction (`PG_CONN_A_B` for A, `PG_CONN_B_A` for B) and `rx_conn` to the partner's direction. `pg_crossmon_build` fills a `struct pg_xstate` with `seq` incremented per frame, the accepted inputs, state, outputs and faults, and calls `pg_xstate_build` with `tx_conn`. `pg_crossmon_rx` accepts a frame only when length and CRC hold with `rx_conn` and the sequence is next; it stores the partner's inputs, state, outputs, faults and `VALVE_DOWN` bit. A telegram with a good CRC and a wrong sequence is not accepted, but it must let you find the stream again: the next one in order is valid.

## Hint 7: conflict, silence and reset

In `firmware/src/crossmon.c`, `pg_crossmon_compare` compares this channel's `VALVE_DOWN` decision with the partner's last valid one. A conflict lasting more than `PG_CROSS_LIMIT_MS` (20 ms) sets `mismatch_latched`; no valid XSTATE for more than 20 ms sets `silence_latched` and `partner_lost`. 19 ms is tolerated and 21 ms faults. `pg_crossmon_fault` reports either latch, `pg_crossmon_partner_lost` reports the current silence, and `pg_crossmon_reset_edge` clears the latches.

## Hint 8: checking the whole loop

After each module change, rerun the sample suite and then the full run. In the full run, read every check detail and look at the node logs in `/tmp/pg/P/dump/n2.log`, `/tmp/pg/N/dump/n2.log`, `/tmp/pg/N/dump/n3.log`, `/tmp/pg/N/dump/n4.log` and `/tmp/pg/E/dump/n2.log`. Check that the controller share from OSSD off to `VALVE_DOWN` off stays under 20 ms, that no fault is reported without a planned cause, and that a fault on one connection does not raise the count on the other. Do not change the nine headers: the grader uses its own copies.

# Hint ladder: PressGuard

For instructors: the image does not contain this file. Give one hint at a time. Hints per level: level 1 (`twohand.c`, `valvemon.c`, `crossmon.c`) 11-12 and 16-19; level 2 (`pg_codec.c`, `supervision.c`) 3-7; level 3 (`inputs.c`, `scan.c`) 8-10 and 20-23; level 4 (`stroke.c`) 13-15. The others explain modules that the level gives complete.

## Hint 1: run the starter and the sample suite, read what fails
Run the untouched starter and the sample suite with `cd /workspace/firmware/tests && make && ./test_sample`. Read every `FAIL` line and the last `SUMMARY` line. Then read `firmware/include/pressguard.h` and the eight headers in `firmware/src/`. Only the modules listed in "Your TODOs" are open, one TODO each; the others are complete. The sample failures tell you which contract is still missing.

## Hint 2: CRC-16 and the transport frame
In `firmware/src/pg_codec.c`, `pg_crc16` must be CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final XOR) with check value 0x29B1 for `"123456789"`. `pg_frame_build` and `pg_frame_parse` wrap `0x7E | dst | src | type | len | payload | crc16`, with the CRC over bytes after the sync byte and before the CRC, high byte first. Check the round trip and the maximum payload limit of 32 bytes.

## Hint 3: CRC-32 with the implicit connection id
In `firmware/src/pg_codec.c`, `pg_crc32` is the reflected IEEE CRC-32 (poly 0xEDB88320, init and final xor 0xFFFFFFFF) with check value 0xCBF43926 for `"123456789"`. `pg_crc32_conn` hashes the four little-endian bytes of `conn_id` first, then the bytes before the CRC field; with connection id 0 the string gives 0x22896B0A. A PDU from another connection must fail as a CRC error, not a sequence error.

## Hint 4: PDU layouts, STATUS and classification
In `firmware/src/pg_codec.c`, `pg_input_build`, `pg_output_build`, `pg_xstate_build`, `pg_input_check`, `pg_output_check` and `pg_xstate_check` use little-endian fields and the connection id from the header. `pg_status_build` and `pg_status_check` use the 8-byte STATUS layout with no PDU CRC-32; the transport CRC is the only checksum. `pg_classify` checks the fixed length and CRC first, then the expected sequence: a wrong length or CRC is `PG_CLASS_CRC`, a good CRC with a wrong sequence is `PG_CLASS_SEQUENCE`, a valid telegram sets `expect` to `seq + 1`, and any error clears `synced`.

## Hint 5: the receiver state and its watchdog
In `firmware/src/supervision.c`, `pg_sup_init` starts unsynchronised with `last_valid_ms` set to the start time. `pg_sup_feed` and `pg_sup_feed_classified` decide whether a telegram is valid, update `synced`, `expect`, `last_valid_ms` and `valid_run`, and record errors in `errors[]`, `last_error` and `error_count`. The `synced` flag is cleared by any error; the first good-CRC telegram on an unsynchronised connection is valid and sets the expectation.

## Hint 6: timeout and passivation
In `firmware/src/supervision.c`, `pg_sup_poll_timeout` raises one `timeout` error when the time since the last valid telegram reaches 30 ms, and `pg_sup_passivated` reports whether any error has passivated the connection. `pg_sup_ok` requires synced, not timed out, and at least `PG_VALVE_RUN` valid telegrams in a row. `pg_sup_passivate` is the forced passivation entry used by the scan when another safety fault occurs.

## Hint 7: reintegration happens on the reset falling edge
In `firmware/src/supervision.c`, `pg_sup_reset_edge` must ignore a rising edge and act only on the falling edge of `RESET`. It reintegrates a passivated connection only when at least `PG_VALVE_RUN` valid telegrams have arrived since the last error; otherwise it leaves passivation in place. Keep `valid_run` counting upward only for consecutive valid telegrams since the last error.

## Hint 8: equivalent and antivalent pairs
In `firmware/src/inputs.c`, `pg_inputs_update` reads the raw input word and checks each of the four pairs in `enum pg_pair`. ESTOP and OSSD are equivalent pairs and must agree; a mismatch is a disagreement. Two-hand pairs are antivalent: pressed is NO closed and NC open, and a disagreement is both contacts closed together. A released two-hand button has NO open and may have NC open or closed; do not raise a discrepancy for that. Keep `two_hand_ok[]` true while the pair agrees.

## Hint 9: discrepancy timing and immediate stop
In `firmware/src/inputs.c`, each disagreement starts a timer in `t0_ms[]`; when it lasts longer than `PG_DISCREPANCY_MS` (50 ms), set that pair's `fault[]` and `lamp_reset`. 49 ms must not fault and 51 ms must. `pg_inputs_stop_now` is separate from the 50 ms timer: it is true at once when the ESTOP pair or the OSSD pair is not in its closed/clear state. `pg_inputs_clear` requires no latched fault and no disagreement running.

## Hint 10: clearing a latched input fault
In `firmware/src/inputs.c`, a faulted pair must first be seen in its open/released state (`cleared_open`) and then in its valid closed/healthy state (`cleared_closed`). For an equivalent pair open is both contacts open and closed is both closed/healthy; for an antivalent pair released is NO open (NC open or closed) and valid closed is NO closed with NC open. `pg_inputs_reset_edge` clears the fault only on a falling edge after both flags are set, and a rising edge never clears. `pg_inputs_faulted` reports any latched fault; `pg_inputs_waiting_reset` reports a fault that has completed open-then-closed and is waiting for the reset edge.

## Hint 11: the two-hand start window
In `firmware/src/twohand.c`, `pg_twohand_update` first records the current left and right button states. If both are pressed together with no prior single press in this attempt, the start is immediate. If one button went down first, remember `first_ms` and `activated`; when the second joins, the start succeeds only while the elapsed time is at most `PG_TWOHAND_MS` (500 ms). 499 ms must start and 501 ms must not.

## Hint 12: holding, releasing and anti-tie-down
In `firmware/src/twohand.c`, `pg_twohand_held` is true only while both buttons are pressed and part of the current valid start; losing either button calls the stop path. `pg_twohand_stop` clears the start and latches `need_release`, so a button that is still held across a stop cannot start another stroke. `pg_twohand_released` is true only when both buttons are up, and that is what clears the need-release condition. `pg_twohand_update` returns true only on the edge of a valid start, not on every scan while held.

## Hint 13: the normal stroke state machine
In `firmware/src/stroke.c`, `pg_stroke_init` starts in state 0 BOOT. `pg_stroke_step` owns the transition through states 0 BOOT, 1 IDLE, 2 CLOSING, 3 MUTED, 4 DWELL, 5 RETURN, 6 STOPPED, 7 LOCKOUT and 8 SAFE. With a permit and a closed E-stop pair, boot goes to IDLE. A valid two-hand start at TDC goes to CLOSING; MUTE_ZONE with consistent position switches goes to MUTED; the ram keeps pressing at 10 mm/s on the slow-down cam (0.6 s) until BDC, and only BDC starts the 200 ms DWELL with both down valves commanded off; after the dwell RETURN goes up until TDC, and a completed full cycle increments `strokes` and returns to IDLE.

## Hint 14: aborts, return-to-TDC and E-stop
In `firmware/src/stroke.c`, `pg_stroke_step` must stop from CLOSING on a curtain break (OSSD pair not both on) or on `twohand_held` going false, sending the stroke to 6 STOPPED with both valves off. Curtain breaks are ignored in MUTED and RETURN. A new two-hand start from STOPPED or below TDC enters 5 RETURN to take the ram to TDC, so the following start at TDC closes; both buttons must be released before the new start. An E-stop is stop category 0: all valves off at once in every state that moves. The state is STOPPED with LAMP_RESET on, and no start is accepted until the emergency stop is closed again and `RESET` has had its falling edge.

## Hint 15: faults, lamps and fault bits
In `firmware/src/stroke.c`, `pg_stroke_step` latches the input, e-stop, communication, valve and partner faults it receives in `struct pg_stroke_in`. Latched input and valve faults enter LOCKOUT (7) with `LAMP_LOCKOUT` on; communication and partner faults enter SAFE (8) with `LAMP_LOCKOUT` off. Fill `faults` with the `PG_FAULT_*` bits, set `lamp_reset` when a fault needs an operator reset, and clear latched faults only on `reset_edge` when the module-level fault inputs are clean. A reset edge that clears nothing changes nothing: the state stays LOCKOUT or SAFE and the next start moves nothing. Set `aborted` and `faulted` on the scans where a stroke ends or a fault latches.

## Hint 16: valve feedback normal and fault cases
In `firmware/src/valvemon.c`, `pg_valvemon_update` compares the valve command bit with the spool switch bit: the switch should be on when the command is off, and off when the command is on. A command change restarts the 30 ms window. If the switch still disagrees after more than `PG_VALVE_LIMIT_MS` (30 ms), set `fault_latched` and remember the time; 29 ms is still inside the transition. Once latched, the fault stays until reset.

## Hint 17: valve fault reset condition
In `firmware/src/valvemon.c`, `pg_valvemon_reset_edge` clears a latched fault only on the reset edge and only if the switch now agrees with the command. `pg_valvemon_init` must clear all fields, including `initialized`, `prev_cmd` and `fault_latched`. Remember that the scan feeds this function the output bit it actually sent and this channel's own spool switch (`VALVE_A_CLOSED` for A, `VALVE_B_CLOSED` for B).

## Hint 18: building and receiving XSTATE
In `firmware/src/crossmon.c`, `pg_crossmon_init` sets `tx_conn` to this channel's sending direction (`PG_CONN_A_B` for A, `PG_CONN_B_A` for B) and `rx_conn` to the partner's direction. `pg_crossmon_build` fills a `struct pg_xstate` with `seq` incremented per frame, the accepted inputs, state, outputs and faults, and calls `pg_xstate_build` with `tx_conn`. `pg_crossmon_rx` accepts a frame only when length and CRC hold with `rx_conn` and the sequence is next; it stores the partner's inputs, state, outputs, faults and `VALVE_DOWN` bit. A telegram with a good CRC and a wrong sequence is not accepted, but it must let you find the stream again: the next one in order is valid.

## Hint 19: conflict, silence and reset
In `firmware/src/crossmon.c`, `pg_crossmon_compare` compares this channel's `VALVE_DOWN` decision with the partner's last valid one. A conflict lasting more than `PG_CROSS_LIMIT_MS` (20 ms) sets `mismatch_latched`; no valid XSTATE for more than 20 ms sets `silence_latched` and `partner_lost`. 19 ms is tolerated and 21 ms faults. `pg_crossmon_fault` reports either latch, `pg_crossmon_partner_lost` reports the current silence, and `pg_crossmon_reset_edge` clears the latches.

## Hint 20: the scan's inputs and reset edge
In `firmware/src/scan.c`, `pg_scan_init` initializes every module, including this channel's INPUT connection id (`PG_CONN_IO_A` or `PG_CONN_IO_B`), and sets the next XSTATE, OUTPUT and STATUS slots. `pg_scan_input` feeds the received INPUT PDU to `pg_sup_feed` and keeps `last_inputs` only when the PDU is valid and its CRC checks. `pg_scan` detects the `RESET` falling edge after boot, calls the reset-edge functions of the input, supervision, valve monitor and cross-monitor modules, and updates `reset_prev` and `booted`.

## Hint 21: the scan's valve, two-hand and stroke inputs
In `firmware/src/scan.c`, `pg_scan` calls the module step functions once per 4 ms scan and fills `struct pg_stroke_in` from their results: `permit` from `pg_sup_ok` and not passivated, `twohand_start`/`held`/`released` from the two-hand module, input faults from the inputs module, comm fault from supervision, valve fault from the valve monitor, partner fault from the cross-monitor, and `reset_edge`. Feed the two-hand module only when the corresponding antivalent pair agrees right now, and arm the valve monitor once a closed spool or a down command has been seen. While the partner's last XSTATE says LOCKOUT or SAFE, pass no `twohand_start` on.

## Hint 22: the scan's outputs, XSTATE, STATUS and slots
In `firmware/src/scan.c`, `pg_scan` composes the four OUTPUT bits from `struct pg_stroke_out`, calls `pg_crossmon_compare` with the resulting `VALVE_DOWN` decision, and saves `last_outputs` for the next scan's valve feedback. `send_output` is due every `PG_TELEGRAM_MS` (8 ms), `send_xstate` every `PG_XLINK_MS` (4 ms), and `send_status` every `PG_STATUS_MS` (100 ms). Build the OUTPUT PDU with this channel's output connection id and a sequence that increments per OUTPUT telegram; build XSTATE with the current accepted inputs, state, outputs and faults; build STATUS with state, faults, `last_comm_error`, `comm_error_count` and `strokes`.

## Hint 23: the supervision error fields in STATUS
In `firmware/src/scan.c`, `pg_scan` copies `last_error` and `error_count` from the supervision receiver into `pg_scan_out` and the STATUS PDU. The error code is 0 none, 1 crc, 2 sequence, 3 timeout. The count must rise once per recorded error: a repeated or dropped telegram raises it by one, and a swapped pair raises it by two. Errors on the other connection are reported by the IO block and must not appear in this channel's STATUS.

## Hint 24: checking the whole loop
After each module change, rerun the sample suite and then the full run. In the full run, read every check detail and look at the node logs in `/tmp/pg/P/dump/n2.log`, `/tmp/pg/N/dump/n2.log`, `/tmp/pg/N/dump/n3.log`, `/tmp/pg/N/dump/n4.log` and `/tmp/pg/E/dump/n2.log`. Check that the controller share from OSSD off to `VALVE_DOWN` off stays under 20 ms, that no fault is reported without a planned cause, and that a fault on one connection does not raise the count on the other. Do not change the nine headers: the grader uses its own copies.
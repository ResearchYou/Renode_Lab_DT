# Hint ladder: PressGuard, level 3

Converted from `docs/hints.md` at 9e7d4cee: hint 1, the hints that file lists for level 3 (8, 9, 10, 20, 21, 22, 23) and hint 24, the same texts, numbered again.

## Hint 1: run the starter and the sample suite, read what fails

Run the untouched starter and the sample suite with `cd /workspace/firmware/tests && make && ./test_sample`. Read every `FAIL` line and the last `SUMMARY` line. Then read `firmware/include/pressguard.h` and the eight headers in `firmware/src/`. Only the modules listed in "Your TODOs" are open, one TODO each; the others are complete. The sample failures tell you which contract is still missing.

## Hint 2: equivalent and antivalent pairs

In `firmware/src/inputs.c`, `pg_inputs_update` reads the raw input word and checks each of the four pairs in `enum pg_pair`. ESTOP and OSSD are equivalent pairs and must agree; a mismatch is a disagreement. Two-hand pairs are antivalent: pressed is NO closed and NC open, and a disagreement is both contacts closed together. A released two-hand button has NO open and may have NC open or closed; do not raise a discrepancy for that. Keep `two_hand_ok[]` true while the pair agrees.

## Hint 3: discrepancy timing and immediate stop

In `firmware/src/inputs.c`, each disagreement starts a timer in `t0_ms[]`; when it lasts longer than `PG_DISCREPANCY_MS` (50 ms), set that pair's `fault[]` and `lamp_reset`. 49 ms must not fault and 51 ms must. `pg_inputs_stop_now` is separate from the 50 ms timer: it is true at once when the ESTOP pair or the OSSD pair is not in its closed/clear state. `pg_inputs_clear` requires no latched fault and no disagreement running.

## Hint 4: clearing a latched input fault

In `firmware/src/inputs.c`, a faulted pair must first be seen in its open/released state (`cleared_open`) and then in its valid closed/healthy state (`cleared_closed`). For an equivalent pair open is both contacts open and closed is both closed/healthy; for an antivalent pair released is NO open (NC open or closed) and valid closed is NO closed with NC open. `pg_inputs_reset_edge` clears the fault only on a falling edge after both flags are set, and a rising edge never clears. `pg_inputs_faulted` reports any latched fault; `pg_inputs_waiting_reset` reports a fault that has completed open-then-closed and is waiting for the reset edge.

## Hint 5: the scan's inputs and reset edge

In `firmware/src/scan.c`, `pg_scan_init` initializes every module, including this channel's INPUT connection id (`PG_CONN_IO_A` or `PG_CONN_IO_B`), and sets the next XSTATE, OUTPUT and STATUS slots. `pg_scan_input` feeds the received INPUT PDU to `pg_sup_feed` and keeps `last_inputs` only when the PDU is valid and its CRC checks. `pg_scan` detects the `RESET` falling edge after boot, calls the reset-edge functions of the input, supervision, valve monitor and cross-monitor modules, and updates `reset_prev` and `booted`.

## Hint 6: the scan's valve, two-hand and stroke inputs

In `firmware/src/scan.c`, `pg_scan` calls the module step functions once per 4 ms scan and fills `struct pg_stroke_in` from their results: `permit` from `pg_sup_ok` and not passivated, `twohand_start`/`held`/`released` from the two-hand module, input faults from the inputs module, comm fault from supervision, valve fault from the valve monitor, partner fault from the cross-monitor, and `reset_edge`. Feed the two-hand module only when the corresponding antivalent pair agrees right now, and arm the valve monitor once a closed spool or a down command has been seen. While the partner's last XSTATE says LOCKOUT or SAFE, pass no `twohand_start` on.

## Hint 7: the scan's outputs, XSTATE, STATUS and slots

In `firmware/src/scan.c`, `pg_scan` composes the four OUTPUT bits from `struct pg_stroke_out`, calls `pg_crossmon_compare` with the resulting `VALVE_DOWN` decision, and saves `last_outputs` for the next scan's valve feedback. `send_output` is due every `PG_TELEGRAM_MS` (8 ms), `send_xstate` every `PG_XLINK_MS` (4 ms), and `send_status` every `PG_STATUS_MS` (100 ms). Build the OUTPUT PDU with this channel's output connection id and a sequence that increments per OUTPUT telegram; build XSTATE with the current accepted inputs, state, outputs and faults; build STATUS with state, faults, `last_comm_error`, `comm_error_count` and `strokes`.

## Hint 8: the supervision error fields in STATUS

In `firmware/src/scan.c`, `pg_scan` copies `last_error` and `error_count` from the supervision receiver into `pg_scan_out` and the STATUS PDU. The error code is 0 none, 1 crc, 2 sequence, 3 timeout. The count must rise once per recorded error: a repeated or dropped telegram raises it by one, and a swapped pair raises it by two. Errors on the other connection are reported by the IO block and must not appear in this channel's STATUS.

## Hint 9: checking the whole loop

After each module change, rerun the sample suite and then the full run. In the full run, read every check detail and look at the node logs in `/tmp/pg/P/dump/n2.log`, `/tmp/pg/N/dump/n2.log`, `/tmp/pg/N/dump/n3.log`, `/tmp/pg/N/dump/n4.log` and `/tmp/pg/E/dump/n2.log`. Check that the controller share from OSSD off to `VALVE_DOWN` off stays under 20 ms, that no fault is reported without a planned cause, and that a fault on one connection does not raise the count on the other. Do not change the nine headers: the grader uses its own copies.

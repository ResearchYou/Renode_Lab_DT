# Hint ladder: PressGuard, level 2

Converted from `docs/hints.md` at 9e7d4cee: hint 1, the hints that file lists for level 2 (3, 4, 5, 6, 7) and hint 24, the same texts, numbered again.

## Hint 1: run the starter and the sample suite, read what fails

Run the untouched starter and the sample suite with `cd /workspace/firmware/tests && make && ./test_sample`. Read every `FAIL` line and the last `SUMMARY` line. Then read `firmware/include/pressguard.h` and the eight headers in `firmware/src/`. Only the modules listed in "Your TODOs" are open, one TODO each; the others are complete. The sample failures tell you which contract is still missing.

## Hint 2: CRC-32 with the implicit connection id

In `firmware/src/pg_codec.c`, `pg_crc32` is the reflected IEEE CRC-32 (poly 0xEDB88320, init and final xor 0xFFFFFFFF) with check value 0xCBF43926 for `"123456789"`. `pg_crc32_conn` hashes the four little-endian bytes of `conn_id` first, then the bytes before the CRC field; with connection id 0 the string gives 0x22896B0A. A PDU from another connection must fail as a CRC error, not a sequence error.

## Hint 3: PDU layouts, STATUS and classification

In `firmware/src/pg_codec.c`, `pg_input_build`, `pg_output_build`, `pg_xstate_build`, `pg_input_check`, `pg_output_check` and `pg_xstate_check` use little-endian fields and the connection id from the header. `pg_status_build` and `pg_status_check` use the 8-byte STATUS layout with no PDU CRC-32; the transport CRC is the only checksum. `pg_classify` checks the fixed length and CRC first, then the expected sequence: a wrong length or CRC is `PG_CLASS_CRC`, a good CRC with a wrong sequence is `PG_CLASS_SEQUENCE`, a valid telegram sets `expect` to `seq + 1`, and any error clears `synced`.

## Hint 4: the receiver state and its watchdog

In `firmware/src/supervision.c`, `pg_sup_init` starts unsynchronised with `last_valid_ms` set to the start time. `pg_sup_feed` and `pg_sup_feed_classified` decide whether a telegram is valid, update `synced`, `expect`, `last_valid_ms` and `valid_run`, and record errors in `errors[]`, `last_error` and `error_count`. The `synced` flag is cleared by any error; the first good-CRC telegram on an unsynchronised connection is valid and sets the expectation.

## Hint 5: timeout and passivation

In `firmware/src/supervision.c`, `pg_sup_poll_timeout` raises one `timeout` error when the time since the last valid telegram reaches 30 ms, and `pg_sup_passivated` reports whether any error has passivated the connection. `pg_sup_ok` requires synced, not timed out, and at least `PG_VALVE_RUN` valid telegrams in a row. `pg_sup_passivate` is the forced passivation entry used by the scan when another safety fault occurs.

## Hint 6: reintegration happens on the reset falling edge

In `firmware/src/supervision.c`, `pg_sup_reset_edge` must ignore a rising edge and act only on the falling edge of `RESET`. It reintegrates a passivated connection only when at least `PG_VALVE_RUN` valid telegrams have arrived since the last error; otherwise it leaves passivation in place. Keep `valid_run` counting upward only for consecutive valid telegrams since the last error.

## Hint 7: checking the whole loop

After each module change, rerun the sample suite and then the full run. In the full run, read every check detail and look at the node logs in `/tmp/pg/P/dump/n2.log`, `/tmp/pg/N/dump/n2.log`, `/tmp/pg/N/dump/n3.log`, `/tmp/pg/N/dump/n4.log` and `/tmp/pg/E/dump/n2.log`. Check that the controller share from OSSD off to `VALVE_DOWN` off stays under 20 ms, that no fault is reported without a planned cause, and that a fault on one connection does not raise the count on the other. Do not change the nine headers: the grader uses its own copies.

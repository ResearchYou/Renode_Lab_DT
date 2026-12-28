# Journal of Ana Georgescu

## Block 1 (~min 0-31)
Read problem completely once, then headers, scan.c, stroke.c and the sample suite. Level 2 only opens pg_codec.c and supervision.c; the other six modules are complete and look sane.
Done in pg_codec.c: reflected IEEE CRC-32, connection id folded as u32 LE ahead of PDU bytes; INPUT/OUTPUT/XSTATE build/check little-endian with CRC-32 in the last 4 bytes; pg_classify returns crc/sequence/ok, sets expect=seq+1 + synced on a valid telegram, clears synced on any error.
Done in supervision.c: one receiver tracks conn_id, sync, expected seq, last_valid_ms, valid_run, error counters. Any error (crc, sequence, timeout) increments count, records last_error, clears sync/seen_valid/valid_run and passivates. Watchdog fires once at >=30 ms silence and sets timed_out; a valid telegram clears timed_out and increments valid_run (clamped at PG_VALVE_RUN). Reintegration only on falling RESET edge with valid_run>=2; pg_sup_passivate forces passivation and clears valid_run. pg_sup_ok requires synced, !timed_out, !passivated, valid_run>=2.
Result: `check` sample suite 24/24 PASS. Not yet run on twin; haven't run untouched starter twin. Note for mentors: spec leaves pg_sup_ok vs passivated interaction slightly implicit (I included !passivated), and forced pg_sup_passivate clearing valid_run is my reading of "needs reset after fault".
Feeling: confidence 4/5, frustration 2/5. Straightforward protocol work; realism of STM32/Zephyr plumbing looks fine, though real nRF91/nRF52 would use crc32 hardware and DMA UARTs, not a 500 us polling worker. The timed worker+ring look like a teaching simplification.
Next: run the twin and inspect which checks fail, especially reintegration timing and F10 boundary.

BLOCK DONE

## Block 2, run 1 (~min 31)
Doing: first twin run. Native hidden suite: 165/167, 2 failures in supervision: "re-synced after 2 valid telegrams" pg_sup_ok expected true while passivated, and the timeout reset test expects pg_sup_ok(&t) && pg_sup_passivated(&t) && reset_edge. My pg_sup_ok wrongly included !passivated; scan.c already ANDs !passivated separately. Fix: drop !passivated from pg_sup_ok.
Expect: hidden native suite passes and 16 board checks run.
Feeling: confidence 3/5, frustration 3/5. Wasteful: the spec header for pg_sup_ok literally says synced + not timed out + 2 valid, so I over-constrained it. Annoying that the whole twin result is blocked by native gate before any plant evidence.
Next: edit pg_sup_ok and rerun twin.

## Block 2, run 2 (~min 31-36)
Doing: reran twin after dropping !passivated from pg_sup_ok.
Result: native 167/167, all 17 board checks PASS, 100/100, seed 292035417. P: 7 strokes, BDC dwell 210-220 ms, O2 stop at 99.25 mm with 36 ms margin, controller share 7.0 ms. N/E faults all classified and bounded (X1 A valve off +31 ms, V1 lockout +40 ms, C1 no fault, XL1-XL6 ignored).
Feeling: confidence 5/5, frustration 1/5. Good exercise. Realism notes for mentors: (1) board model is a clean idealisation: UART TX/RX is polled from a 500 us worker and timing is deterministic to the millisecond, whereas real nRF52/nRF91 UARTE+DMA + Zephyr workqueue jitter would eat into the 20 ms share; the 7 ms share leaves plenty of real-world headroom. (2) Spool switches and OSSD/ESTOP transitions are bounce-free and exactly aligned to 4 ms scans; real contacts bounce and need debounce, which this spec silently ignores. (3) Zephyr plumbing is plausible but a real safety channel would use hardware CRC, independent watchdogs, and dual-channel cross-check in an MPU-partitioned design rather than one firmware image on two boards with a role word in flash. (4) Hidden native suite caught an over-constrained pg_sup_ok (I included !passivated); students will likely hit the same subtle point: pg_sup_ok is true while passivated, and the caller (scan.c) ANDs !passivated separately. Mentors should explain that layering up front. (5) The task statement is very long (500+ lines) with the key timing numbers spread across tables; students will miss pg_classify clearing synced on sequence errors or the 30 ms boundary. (6) Reintegration needs 2 valid telegrams before the RESET falling edge; the rejection message from the native gate made the fix easy, but there is no early feedback on the board until the whole hidden native suite passes.

BLOCK DONE


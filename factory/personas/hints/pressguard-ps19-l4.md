# Hint ladder: PressGuard, level 4

Converted from `docs/hints.md` at 9e7d4cee: hint 1, the hints that file lists for level 4 (13, 14, 15) and hint 24, the same texts, numbered again.

## Hint 1: run the starter and the sample suite, read what fails

Run the untouched starter and the sample suite with `cd /workspace/firmware/tests && make && ./test_sample`. Read every `FAIL` line and the last `SUMMARY` line. Then read `firmware/include/pressguard.h` and the eight headers in `firmware/src/`. Only the modules listed in "Your TODOs" are open, one TODO each; the others are complete. The sample failures tell you which contract is still missing.

## Hint 2: the normal stroke state machine

In `firmware/src/stroke.c`, `pg_stroke_init` starts in state 0 BOOT. `pg_stroke_step` owns the transition through states 0 BOOT, 1 IDLE, 2 CLOSING, 3 MUTED, 4 DWELL, 5 RETURN, 6 STOPPED, 7 LOCKOUT and 8 SAFE. With a permit and a closed E-stop pair, boot goes to IDLE. A valid two-hand start at TDC goes to CLOSING; MUTE_ZONE with consistent position switches goes to MUTED; the ram keeps pressing at 10 mm/s on the slow-down cam (0.6 s) until BDC, and only BDC starts the 200 ms DWELL with both down valves commanded off; after the dwell RETURN goes up until TDC, and a completed full cycle increments `strokes` and returns to IDLE.

## Hint 3: aborts, return-to-TDC and E-stop

In `firmware/src/stroke.c`, `pg_stroke_step` must stop from CLOSING on a curtain break (OSSD pair not both on) or on `twohand_held` going false, sending the stroke to 6 STOPPED with both valves off. Curtain breaks are ignored in MUTED and RETURN. A new two-hand start from STOPPED or below TDC enters 5 RETURN to take the ram to TDC, so the following start at TDC closes; both buttons must be released before the new start. An E-stop is stop category 0: all valves off at once in every state that moves. The state is STOPPED with LAMP_RESET on, and no start is accepted until the emergency stop is closed again and `RESET` has had its falling edge.

## Hint 4: faults, lamps and fault bits

In `firmware/src/stroke.c`, `pg_stroke_step` latches the input, e-stop, communication, valve and partner faults it receives in `struct pg_stroke_in`. Latched input and valve faults enter LOCKOUT (7) with `LAMP_LOCKOUT` on; communication and partner faults enter SAFE (8) with `LAMP_LOCKOUT` off. Fill `faults` with the `PG_FAULT_*` bits, set `lamp_reset` when a fault needs an operator reset, and clear latched faults only on `reset_edge` when the module-level fault inputs are clean. A reset edge that clears nothing changes nothing: the state stays LOCKOUT or SAFE and the next start moves nothing. Set `aborted` and `faulted` on the scans where a stroke ends or a fault latches.

## Hint 5: checking the whole loop

After each module change, rerun the sample suite and then the full run. In the full run, read every check detail and look at the node logs in `/tmp/pg/P/dump/n2.log`, `/tmp/pg/N/dump/n2.log`, `/tmp/pg/N/dump/n3.log`, `/tmp/pg/N/dump/n4.log` and `/tmp/pg/E/dump/n2.log`. Check that the controller share from OSSD off to `VALVE_DOWN` off stays under 20 ms, that no fault is reported without a planned cause, and that a fault on one connection does not raise the count on the other. Do not change the nine headers: the grader uses its own copies.

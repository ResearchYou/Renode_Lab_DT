# Journal of Sofia Martins

## Block 1, start (~min 0)
I read problem.md and the renode README. I do not know Zephyr, Renode, CRC, Modbus or RTOS, so I am noting the terms I had to look up in the problem statement: PDU, telegram, black channel, OSSD, CRC-16, CRC-32, connection id, watchdog, passivation, reintegration, 1oo2, TDC/BDC. The glossary defines most of them; "NC"/"NO" (normally closed/open) are not spelled out but the input table makes the meaning clear.

I read pressguard.h and the eight module headers. The starter TODO comments tell me the contracts. I ran the untouched starter with the twin (run 1): score 14/100, only 3/15 checks pass, the hidden native suite says passed=37 failed=111, mostly CRC32/CRC16. That matches the "run the starter first" advice in the hint topics.

Equations I am writing down before coding (source: problem/problem.md "The telegrams"):
- CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor. Check "123456789" -> 0x29B1.
- IEEE CRC-32 reflected: poly 0xEDB88320, init 0xFFFFFFFF, final xor 0xFFFFFFFF. Check "123456789" -> 0xCBF43926.
- pg_crc32_conn(id, data, len): same CRC-32 over id as little-endian 4 bytes then data. Check id 0, "123456789" -> 0x22896B0A.
- Transport frame: 7E | dst | src | type | len | payload | crc16 hi, crc16 lo. CRC-16 covers dst..payload (everything after sync, before CRC).
- INPUT 9 bytes: seq u16 LE, inputs u16 LE, io_status u8, crc32 u32 LE over conn_id LE || first 5 bytes.
- OUTPUT 8 bytes: seq u16 LE, outputs u8, ch_status u8, crc32 u32 LE over conn_id LE || first 4 bytes.
- XSTATE 12 bytes: seq u16 LE, inputs u16 LE, state u8, outputs u8, faults u16 LE, crc32 u32 LE over conn_id LE || first 8 bytes.
- STATUS 8 bytes, no PDU CRC-32: state u8, faults u16 LE, last_comm_error u8, comm_error_count u16 LE, strokes u16 LE.

Plan for this block: TODO 1 (pg_codec.c), then run `check` on the sample suite.

## Block 1, check 1 (~min 12)
Did: implemented pg_codec.c (CRC-16/CCITT-FALSE, CRC-32, CRC-32 with connection id as LE first 4 bytes, transport build/parse, INPUT/OUTPUT/XSTATE/STATUS build/check, pg_classify with expected sequence and clearing synced on error).
First `check` call failed with code 255 and "platform problem, not your code"; I tried once more and it worked.
Result: sample suite PASS crc32 check value CBF43926, PASS input vector CRC round-trip connection A, PASS output vector round-trip A->IO. The other 20 checks still fail because TODOs 2-8 are stubs. SUMMARY pass=4 fail=20.
Feeling: confidence 3/5, frustration 2/5. CRC was new to me, but the check values matched the first time. The "conn_id little-endian ahead of PDU bytes" wording was the part I had to read twice; the worked example confirmed the byte order.
Next: TODO 2 supervision.c: sync, 2-valid-telegram run, 30 ms watchdog, passivation and reset-edge reintegration.

## Block 2, check 3 (~min 155)
Did: implemented supervision.c: per-connection sync/expect via pg_classify, valid_run counter, 30 ms watchdog (pg_sup_poll_timeout fires once per timeout, sets timed_out), any error records errors[PG_ERR_*], increments error_count, sets last_error, clears synced/valid_run/seen_valid and passivates. Reintegration only on falling edge (reset_prev && !reset_now) when passivated and valid_run >= 2. pg_sup_ok also requires !passivated.
Result: the three supervision sample checks pass (first good syncs but needs 2, two valid enable valve, watchdog at 30 ms). SUMMARY pass=7 fail=17.
Feeling: confidence 3/5, frustration 2/5. I had to decide whether pg_sup_ok includes !passivated; the header says "valve may run", so I included it. I am not sure whether a timeout should clear on the next valid frame; I clear timed_out on a valid telegram while passivation stays until reset.
Next: TODO 3 inputs.c (equivalent/antivalent pairs, 50 ms discrepancy, stop_now immediate, open-then-closed reset clearing).

## Block 3, check 4 (~min 207)
Did: implemented inputs.c. Equivalent pairs ESTOP/OSSD agree only when bits equal; disagreement starts a timer and faults when now - t0 > 50 ms (49 tolerated). Antivalent pairs disagree only when both NO and NC closed (1,1); released is NO open with NC either way; valid pressed is NO=1, NC=0. stop_now = not(ESTOP both closed) or not(OSSD both on). stop_now is computed every update with no 50 ms wait. Fault latches set fault[], lamp_reset, cleared_open=false; while faulted, pair must be seen open then closed to set cleared_open/cleared_closed; reset falling edge clears only those flags. pg_inputs_clear false if any fault or timer running. pg_inputs_waiting_reset true for faulted pair with cleared_open&&cleared_closed.
Result: all three inputs sample checks pass (resting clear, resting not stop, 51 ms discrepancy faults). SUMMARY pass=10 fail=14.
Feeling: confidence 3/5, frustration 3/5. The wording "seen in its released ('open') state" was ambiguous for an antivalent pair because normally released has NC closed; I chose NO open as released, based on the header sentence "a released pair has NO open, with NC open or closed". I am not certain hidden tests agree for "both open" on two-hand pairs.
Next: TODO 4 twohand.c.

## Block 4, check 8 (~min 277)
Did: implemented the remaining modules in one go because time is short: twohand.c (500 ms window inclusive, both-released rearm, stop sets need_release), valvemon.c (30 ms disagreement either direction, reset edge only if switch agrees), crossmon.c (seq/CRC check, >20 ms conflict or silence latches), stroke.c (states 0-8, cycle, aborts, E-stop stop waiting reset edge, latched faults clear only on reset edge when module condition is clear), scan.c (timers 4/8/100 ms starting at init, reset edge distributed to modules before stroke step, valve monitor fed previous output command and own spool switch, precise fault-bit masking from inputs.fault).
Result: sample suite SUMMARY pass=24 fail=0! The earlier platform check failures were transient.
Feeling: confidence 4/5, relief 5/5 for the sample suite, but I am nervous because the twin checks have timing details (crossmon compare uses previous outputs, comm fault handling, door open/closed clearing for antivalent pairs).
Next: run the twin (run 2) and read the 15 check details.
Attempted `run-twin` at the end of the block: it said the 446 changed lines this block took about 297 minutes and used up the 203 minutes left before the hard limit of 480, so there was no time for a run. I will run the twin at the start of the next block without changing code first.

BLOCK DONE
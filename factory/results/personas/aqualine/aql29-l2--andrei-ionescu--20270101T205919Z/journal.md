# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: transact.c and sched.c are stubs with TODOs. Skimmed problem.md after.
Two things to implement: mb_transact (three tries, 50-200 ms retry spacing, busy exception 0x06 retried without
counting, mark offline after 3 fails) and the fixed-grid poll schedule with 1 s offline probes and an HMI
write within 200 ms of an alarm change.
Familiar Modbus RTU stuff from work (DBC/CANoe is not Modbus but same idea); Zephyr k_usleep is fine.
Feeling: confident, 4/5. This is a transaction state machine and a timer table, not rocket science.
Next: write both files in one go, then run the host tests.

## Block 1, check 01 (~min 30)
Doing: wrote mb_transact (three requests, 50 ms wait + 100 ms reply timeout, busy 0x06 retried without
counting, offline after three failures, TX_CRC/TX_BAD_FRAME/TX_TIMEOUT mapped from the last failure) and the
fixed-grid scheduler with offline 1 s probes and immediate HMI write on alarm change.
Expect: all host tests pass.
Result: test_modbus, test_control and test_master all pass on the first try.
Feeling: confidence 5/5. Straightforward state machine, tests agree with my reading.
Annoyance: I wrote 105 lines in one block and the harness charges the block 30 minutes instead of 20 (pace
70). Fine, but in industry nobody counts your typed lines per 20 minutes.
Next: run the twin and see what the real bus says.

## Block 1, run 01 (~min 30+)
Doing: ran the twin with the transaction layer and fixed-grid scheduler.
Expect: most checks green; watch poll-period during the analyzer outage and the HMI alarm latency.
Result: 47 of 47 points on the first twin run. response-timeout 152 ms retries, offline detected 545 ms after
9.0 s, busy retried 50 ms later, noise resync 53 ms, bus utilization 18.2 %, scada-mirror 28/28.
Feeling: confidence 5/5, very pleased; the first-shot host tests predicted the twin exactly.
Next: nothing left, task passed in one run. Would put it on my CV, though the Zephyr side barely touched
devicetree/Kconfig and the harness line-typing cost was annoying.

BLOCK DONE
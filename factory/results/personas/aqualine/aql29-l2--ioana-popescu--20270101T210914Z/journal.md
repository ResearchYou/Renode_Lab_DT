# Journal of Ioana Popescu

## Block 1 (~min 0-34)
Read problem.md top to bottom, then re-read "The transaction" and "The schedule" (source: problem.md).
Doing: replaced the stub in transact.c with retries, a gap between requests, busy retry and offline reporting. I was surprised my edit counted 42 typed lines, over the 25 pace, so I slowed down.
Expected: native tests for mb_transact pass.
Result: `check` shows test_answer, test_bad_frames and test_busy PASS; test_silence still fails only because sched_offline and alarm bits are still stubs. The schedule tests still fail (starter table).
Feeling: confidence 3/5, frustration 2/5. Nu inteleg de ce am scris asa mult in transact.c; trebuie sa fiu mai scurta in sched.c.
Next: implement sched.c next block, but keep the edit under the line allowance.
BLOCK DONE

## Block 2 (~min 34-60)
Doing: wrote the schedule in sched.c (source: problem.md "The schedule" and starter comments in test_master.c): periods per unit, staggered start times, due times kept on a grid, offline probes every 1 s, analyzer valid cleared, HMI forced due on alarm change.
Expected: host tests all pass, then first twin run shows which timing/plant checks still fail.
Result: `check` says test_master all pass (test_answer, test_silence, test_bad_frames, test_busy, test_poll_table, test_alarm_write, test_outage).
Feeling: confidence 4/5, a little proud that the schedule was shorter than transact.c.
Next: run the twin for the first time and read the failing checks.
PRE-RUN: first twin run with host tests green. Expect many checks green, maybe timing details or mirror issues.
Result: first twin run PASSED all 47 of 47 points! Poll period p95 222 ms, bus 17.9%, all functional/safety checks green.
Feeling: confidence 5/5, very relieved. I did not need hints and it worked first try on the twin.
Next: nothing left, the lab passed.
BLOCK DONE


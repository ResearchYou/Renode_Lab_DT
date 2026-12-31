# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem once. It is long and I had to slow down at the checks and faults table. I understand the task is in transact.c and sched.c: first the transaction with retries/busy/offline, then the poll table.
Intention: start with mb_transact like the "Where to start" section says, then run the host tests.
Feeling: confidence 2/5, a bit anxious; the glossary has many bus timing terms and I am not sure about T3.5.
Next: rewrite mb_transact with up to three requests, retry delay 50..200 ms, busy handled separately and online/offline calls.

## Block 1, after change (~min 20)
Doing: rewrote mb_transact with three attempts, 60 ms reply wait, 50 ms retry delay, separate busy retry and offline/online calls. I also treated a broken (SPLIT) frame as bad and used the parse result to distinguish TX_CRC from TX_BAD_FRAME (source: problem.md "Your task: the transaction" and bus_uart.c comment for broken).
Expect: transaction tests pass, schedule tests still fail because sched.c is untouched.
Result: ran check. test_answer, test_bad_frames, test_busy pass. The failures left are all schedule ones (offline state, poll table, alarm write, outage). I typed 41 lines, over my usual 25 pace but inside the 50 hard allowance, so the block cost about 33 minutes.
Feeling: confidence 3/5, relief that the retry/busy logic works in the sample tests, but worried about time because the schedule still needs writing.
Next: implement sched_offline/sched_online_again, sched_alarm_changed and the poll table in the next block.
BLOCK DONE

## Block 2 (~min 33)
Doing: implemented sched_offline/sched_online_again with alarm updates and analyzer-valid clearing, sched_alarm_changed to pull the HMI write due right away, and the poll table with fixed periods, earliest-due selection, 1 s offline probes and skipped missed slots. Also made sched_run advance from the old due time so late actions do not shift later ones (source: problem.md "Your task: the schedule").
Expect: all host tests pass, then the twin may still show timing problems.
Result: check passed all tests including test_master. Ran the twin once: 47 of 47 points, all checks PASS. My first full twin run passed. The only things I had to think about were the retry spacing (60 ms wait + 50 ms sleep gave 112 ms request spacing, inside 50..200 ms) and keeping the 200 ms grid fixed.
Feeling: confidence 5/5, very relieved and a little surprised it passed on the first twin run; typing 33 lines cost 26.4 minutes but it was worth it.
Next: nothing, the lab is finished. I would like to review the timing checks later for the exam.
BLOCK DONE


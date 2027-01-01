# Journal of Darius Stan

## Block 1, start (~min 0)
Read problem.md quickly — mostly skimmed for the two files to change: transact.c and sched.c. Ran `check`: frame and control tests pass, test_master fails 14 things as expected.
Plan: write mb_transact first (retries, CRC/bad frame retry, busy retry, offline after 3 fails). Expect test_answer/silence/bad_frames/busy to go green, schedule tests still red.
Feeling: confidence 3/5, frustration 2/5. C looks weird (uint8_t? size_t?) but the stub gives me the shape.
Next: edit transact.c and run check.

## Block 1, after check (~min 30)
Did: wrote mb_transact in transact.c with 3-attempt retry loop, CRC/bad-frame retry, busy retry, offline/online calls.
Result: check now has 30 typed lines (costs 30 min of my block). test_answer, test_bad_frames and test_busy PASS. Remaining failures are all sched.c things (offline flags, poll table, alarm write), because sched_offline/sched_alarm_changed are still stubs.
Feeling: confidence 3/5, frustration 3/5. Annoying that typing the loop ate my whole block so I can't touch sched.c yet.
Next: implement sched.c online/offline and polling in the next block.
BLOCK DONE

## Block 2, start (~min 30)
Doing: replace remaining sched.c stubs: online/offline flags + analyzer_valid reset + alarm bits, alarm_changed wakes HMI, per-item due table with period advance and 900 ms offline probes.
Expect: test_master all green.
Feeling: confidence 3/5, frustration 2/5. The schedule arithmetic with due_us is the fiddly part.
Result: ran `check` — all host tests PASS (test_modbus, test_control, test_master). Typing 24 lines, block costs 24 min.
Next: run the twin to see which real checks pass. Expect most of them, maybe timing edges around probes/retries.
Result: twin run 01 — 47 of 47 points, task progress 11 of 11 beyond starter. Everything green: poll coverage, 200 ms period, retries 152 ms, probes 923 ms, offline bits, busy retry, mirror, chlorine band, failsafe doses, all of it. Only one run used.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it all passed first try; the C stub did most of the hard work.
Next: nothing left, done.
BLOCK DONE


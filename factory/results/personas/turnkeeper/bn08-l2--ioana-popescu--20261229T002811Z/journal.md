# Journal of Ioana Popescu

## Block 1, start (min 0)
Read the problem statement once top to bottom. Level 2 adds lost tokens, successor search, new masters, and being alone. The statement says two pure functions are missing first: tk_next_address and tk_slot_us, and I can test them with `check`. I will write those two first, the way the table says, then run `check`.
Feeling: a bit anxious, confidence 2/5. The rest of the requirements look big, but I'll go section by section.

## Block 1, check (~min 12)
Doing: wrote tk_next_address and tk_slot_us (source: problem.md table). Ran check: 24 of 24 passed.
Then started the level-2 state machine: added state variables, timers, and made the receive loop sleep 1 ms and remember the last bus activity. check still passes and compiles.
Result: host tests all green. The twin is not ready yet because nothing makes a token on silence or retries.
Feeling: confidence 2/5, a little tired. The retry/search/new-master rules in the statement are a lot to keep in my head.
Next: finish the state machine: retry at 27 ms, search, poll between me and successor, and alone mode.
BLOCK DONE

## Block 2, state machine helpers (~min 42)
Doing: added ack_wait() with 27 ms timeout, poll_send(), and handles for POLL_REPLY and hearing the successor start. use_token() now enters ST_WAIT_ACK.
Result: check compiles and 24 of 24 host tests still pass. I typed 27 lines, a little over the 25-line pace, so this block cost 21.6 minutes.
Feeling: confidence 2/5. The timer loop is not written yet, so the twin still cannot retry or search; I want to test it soon before adding more.
Next: put the timeout handling in the main loop and try one run-twin.
BLOCK DONE

## Block 3, finish state machine (~min 82)
Doing: added tick() for the 27 ms retry, successor search, and alone mode; added polling for new masters in use_token() every 25 tokens; cancelled the successor wait when any byte arrives so a bad header frame does not draw a retry. Also fixed the earlier poll reply to set successor = probe.
Result: first run-twin (run-01) was 44/55: new-master, poll-rate, ignores and turn failed. After the fixes, run-02 passed 55/55, 22/22 checks. I typed 50 lines this block and it took 40 minutes, so I am at minute 82 of 120.
Feeling: very relieved, confidence 5/5. The 1 ms sleep keeps the processor at 2%, well under the idle limit, and the token/search/sole checks are green.
Next: nothing needed; task passed. I would still like to understand the retry timing for the exam.
BLOCK DONE
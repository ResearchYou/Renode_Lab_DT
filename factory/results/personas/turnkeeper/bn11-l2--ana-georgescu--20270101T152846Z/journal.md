# Journal of Ana Georgescu

## Block 1, before run 1 (~min 39)
Read problem.md once. Implemented tk_next_address/tk_slot_us; added a small state machine in turnkeeper.c: token pass wait 27 ms, one retry, 15-address search skipping self, periodic between-us poll every 25 tokens, and lone mode polling every 200 ms with reports every 100 ms. All waits are timed k_msgq_get sleeps, so CPU should stay idle. Host `check`: 24/24 pass.
Expect: build clean; level 1 checks still pass; retry/search/lost-token/new-master/poll-rate/sole hopefully start moving. Hardware realism note: 27 ms wait is inside the 25-30 ms target; the twin's zero-time UART send makes frame-start detection look cleaner than real MS/TP.
Feeling: confident 4/5, slight worry about R13 poll interval vs 300-token window if the gap has many addresses.
Next: run-twin and read the first failing check.

## Block 1, after run 1 (~min 42)
Doing: ran the twin on seed 31318360.
Result: 20/22 checks pass. Only ignores (R8) and turn (R2) fail: at 1383496 I retried the token to 5, 21 ms after 5's badhdr frame ended at 1362234. The badhdr frame is from my successor, but tk_rx_byte drops it, so my ST_WAIT_SUCC timer did not see that the successor had started; I retried and the grader treats that frame as unowed after a badhdr frame.
Feeling: good 4/5. Everything else (retry, search, new-master, lost-token, sole, poll-rate, idle) is green, so the state machine timing is sound.
Next: cancel ST_WAIT_SUCC on any received byte (a successor that starts, even with a malformed frame, means the bus is not silent), then rerun.
BLOCK DONE

## Block 2, before run 2
Doing: clear ST_WAIT_SUCC on any received byte, so a successor that transmits even a malformed frame counts as started and I do not retry.
Expect: ignores and turn go green; all previously passing checks stay green.
Feeling: confident 4/5.
Next: run-twin.

## Block 2, after run 2
Result: 55/55, all 22 checks green, verdict pass (seed 170589731). The previous two failures are fixed and nothing regressed.
Feeling: very good 5/5. Realism notes for the mentors: the twin's zero-time UART send makes the 25-30 ms retry and 300 ms poll timing clean; on real MS/TP students will also have to handle byte times, turnaround delay and driver-enable timing, none of which is graded here. Bad-header frames are dropped by tk_rx_byte, so the natural place to learn that a silent-bus retry must not fire when the successor did transmit is a hint or a check message like the one I got. The 500 ms + 10 ms x address slot rule and the poll rotation between self and successor are the two things students will most likely misread.
BLOCK DONE
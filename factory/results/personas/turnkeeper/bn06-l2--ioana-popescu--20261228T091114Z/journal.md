# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md section by section, then the two starter files and renode README.
The level 1 code is given; I must write the two pure functions and then deal with lost tokens,
slow points and being alone. Not used to CRC/volatile/threads much, so I copy patterns from the starter.
Filled in tk_next_address (increment mod 16, skip self) and tk_slot_us (500000 + 10000*self)
from the table in problem.md "What you write".
Expect: host tests for the two functions pass, the rest still fails.
Result: 24 of 24 host tests pass. Good.
Next: run the twin once to see the baseline and read the report.

## Block 1, run 1 (~min 10)
Ran the twin. Lost-token, retry, search, postponed, deferred, sole, poll-rate and turn fail; frame-check, idle, poll-answer, request, outbox pass.
In bus.log our frames are the RX lines; at 1353992 a slow READ blocks the bus thread 300 ms, so the token from 8 is missed/retried and we send two tokens.
Started adding level 2 state: pending slow-request slots, 8 worker threads, timeout constants and a send() that records last_act.
Expect: still same checks failing, just infrastructure. Next block: wire postponed replies and the timeout state machine.
Result: host check still 24/24, compiles. Block used 39 typed lines.
BLOCK DONE

## Block 2 (~min 31)
Added send_deferred() and changed request(): slow points now get TK_POSTPONED immediately and a slot in pend[] queued to a worker; fast points still answered at once. use_token sends deferred data first if ready, else one queued report, then sets state S_WAIT_SUCC with a 27 ms deadline.
Idea copied from problem.md R14/R15 ("answer Reply Postponed", "data then goes with a token"). Workers not started yet and tk_run still blocks forever with no timeouts, so not runnable as intended.
Result: check compiles, 38 typed lines.
BLOCK DONE

## Block 3, run 2 (~min 62)
Wrote the main loop with timeouts instead of K_FOREVER: retry token once after 27 ms, then search polls upwards 27 ms each, lost-token after tk_slot_us, poll-reply gives token to new successor, sole state polls every 250 ms and sends a queued report. Started the 8 slow-read workers.
Expect: retry/search/lost/postponed/deferred/sole mostly pass; my poll in use_token is not written yet so new-master and poll-rate still fail.
Next: run the twin.
Result: first run failed build (static before K_MSGQ_DEFINE), fixed it; second run 50/55, 20 of 22 checks pass. Only new-master and poll-rate fail because use_token still passes the token directly without polling between self and successor.
Feeling: relieved, confidence 4/5. Next: add the periodic poll in use_token.
BLOCK DONE

## Block 4, run 4 (~min 102)
Added polling in use_token: every 20 tokens I poll one address between me and successor (rotation through that interval, skip self), then S_POLL waits 27 ms for POLL_REPLY; on reply handle gives the token to the new master, on timeout the token goes to the old successor.
Expect: new-master and poll-rate now pass, all 22 checks green.
Next: run the twin.
Result: 55/55, all 22 checks pass, verdict=pass. The periodic poll between self and successor fixed both remaining checks. Idle still only 1% of a never-idle processor. Very relieved, confidence 5/5.
BLOCK DONE
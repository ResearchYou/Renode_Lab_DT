# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the statement, saw two little functions at the bottom of tk_frame.c with examples. That looks like the easy part: next address skips self, and slot time is 500000 + 10000*address. The other stuff (token, polls, timing) looks like a lot of reading, I'll get the host tests green first.

## Block 1, check (~min 5)
Did: wrote tk_next_address (skip self) and tk_slot_us (500000 + 10000*self).
Result: 24 of 24 host tests PASS. Nice.
Feeling: confidence 3/5.

## Block 1, run 1 (~min 10)
Did: ran the twin to see what's left.
Result: 16 of 22 checks pass, 38/55 points. Fails: retry, search, new-master, lost-token, sole, poll-rate. The simulator says my node has to resend the token, search addresses, poll for new masters and make its own token after silence. My code only answers a token and passes it on.
Feeling: confidence 2/5, frustration 2/5. This is a lot of hardware/timing stuff, not like Codeforces.
Next: write the token retry + search + poll loop in turnkeeper.c.
BLOCK DONE

## Block 2, run 2 (~min 45)
Did: added a 1 ms timer loop in turnkeeper.c. After sending the token, if nothing happens in 27 ms send it again once, then poll the successor and upward addresses one per 27 ms; if the bus is silent for 500+10*address ms, send the token myself. Poll replies from the searched address become the new successor.
Expect: retry, search and lost-token go green; new-master, poll-rate, sole still red.
Feeling: confidence 2/5, this timer code is ugly and I am not sure if the first poll should be the dead successor or the one after it.
Result: retry and lost-token PASS (44/55, 18/22). Search FAIL: after silent station 4 my search began at 4, it says it should begin at 5. New-master, poll-rate, sole still fail.
Next: start search at tk_next_address(successor, self), then add new-master polling and alone mode.
BLOCK DONE

## Block 3, run 3 (~min 80)
Did: fixed search to start after the silent station. Added a token counter that every 25 tokens polls one address between me and my successor, and an "alone" mode that sends queued reports each tick and polls a different address every 250 ms; a poll reply gives that station the token.
Expect: search, new-master, poll-rate, sole hopefully all green. Not sure about the report-without-token in alone mode.
Feeling: confidence 2/5, lots of state numbers (3,4,5) but the pattern is clear now.
Result: 55/55, 22/22 checks, verdict pass. All four fixed.
Feeling: confidence 5/5, pretty happy. The timer state machine was annoying but it worked once the poll order was fixed.
BLOCK DONE


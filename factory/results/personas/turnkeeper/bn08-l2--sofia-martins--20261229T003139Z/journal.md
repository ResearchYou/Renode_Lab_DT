# Journal of Sofia Martins

## Block 1, start (~min 0)
I read problem.md, the Renode README and the two source files.

Abbreviations I do not understand / are not defined in problem.md:
- MS/TP (used for the rules and timings, never expanded)
- CRC (in the code comments as "reflected CRCs", the statement only says frame checks)
- RTOS, ISR? (not in problem.md but in the code: "the receive interrupt")
- UART/console (Renode README uses UART4 as console, USART2 for the bus; not explained)
- "twin", "seed", "checks" (I think these are the grader's simulation and tests, but "trusted-inputs" is never explained)

Math for the two required functions:
- next(a, self): a <- (a+1) mod 16; if a == self then a <- (a+1) mod 16; return a.
  Example self=3: 4->5, 15->0, 2->3=self so ->4. Matches the table.
- slot(self): 500 ms + 10 ms * self = 500000 + 10000*self us.
  self=2: 520000, 3: 530000, 4: 540000. Matches.

Ambiguities noted for later (level 2 state machine):
- R11 says "within 25 to 30 ms" but the limit column says "each wait from 18 to 42 ms".
- R12 says "one each 25 to 30 ms" but "each wait from 18 to 42 ms".
- R13 says "Every 50 tokens, or oftener but not oftener than every 25" and the limit says "16 to 70 tokens of yours between polls". I take it the safe design is one poll every 50 of my tokens.
- R14/R15 in level 1 are referenced as "at most 6 tokens of yours pass while a report is queued or a slow answer is ready".
- R17: "trusted-inputs" and the idle check are mentioned but not defined in detail.

Plan for this block: write the two pure functions and run `check`.

## Block 1, check (~min 12)
Doing: wrote tk_next_address (increment mod 16, skip self) and tk_slot_us (500000 + 10000*self).
Expect: all host sample tests pass.
Result: 24 of 24 passed. Build and pure tests are green.
Feeling: confidence 4/5, frustration 1/5. The two functions were exactly the formulas in the table.
Next: design the level 2 state machine for lost token, retry, search, new masters and sole node. I have to be careful with the timings: the statement gives two different ranges (25-30 ms in the text, 18-42 ms in the limit column); I will choose ~25-30 ms waits as stated in the text, since they fit inside both.

BLOCK DONE

## Block 2, baseline run (~min 22)
I asked the TA for the first hint. It says: write the two functions first (done), then list what the node waits for when the bus is silent: a successor to start, a polled station to start, its own slot, its next turn when alone. Each is one deadline and one thing to do when it passes.
Before writing the state machine I will run the untouched level 1 solution to see the actual node address, successor and the bus.log/report format.
Expect: the six new checks fail; the level 1 checks pass.
Feeling: confidence 3/5, curiosity 4/5. Seeing the report will tell me what "start" means in the log.

## Block 2, baseline result and design (~min 34)
Result: the given level 1 solution passes all level 1 checks and idle (0% of the instruction limit), but fails the six R10-R13/R16 checks. The report says my address is 3 and my initial successor is 5; plan.txt shows the masters are 5, 7, 10 and events: 5 dies at ~2.5 s, 6 joins at ~3.8 s, 10 is lost at ~10.6 s, 6 is lost at ~12.9 s, killall at ~14.7 s, 0 joins at ~18.2 s. Reports queue at ~16.2 s and ~17.4 s while alone.
Lost-token check: expected my first token byte 530 ms after the last bus byte, allowed -4 to +6 ms. Other station slots are 570 ms (7) and 600 ms (10), so I must not sleep past my own deadline.
The report also says retry expects one second token 18-42 ms after the first, then a search 18-42 ms later. I will use one 27 ms wait for all of these (successor start, retry, search poll, new-master poll), sleeping in tk_bus_get with the remaining time as timeout.

Design:
- Track last_us = time of the last byte on the bus (received b.t_us, or tk_now_us() after send).
- States: NORMAL (silence deadline last_us + slot), USE (waiting for successor after token), RETRY (after re-sent token), SEARCH (polling from successor upwards, 15 addresses then alone), NEWPOLL (poll between me and successor when my_tokens reaches 50), SOLE / SPOLL (alone: poll one address every 250 ms and send queued reports).
- On a valid frame from the successor in USE/RETRY, go back to NORMAL.
- On POLL_REPLY from the polled address in SEARCH/NEWPOLL, that station becomes successor and immediately gets the token.
- New-master poll when my_tokens >= 50, reset counter, rotate cursor through addresses strictly between self and successor.
- In SOLE, one poll each 250 ms (well under 300 ms) rotating through all 15 other addresses, and send one queued report per cycle (under 600 ms; full cycle 3.75 s saves a new master within 7 s).

This block I typed 29 lines: state declarations, last_us update in send, send_token, pick_between. Next block: on_timeout and use_token.

BLOCK DONE

## Block 3, timeout handling and token use (~min 78)
Doing: added on_timeout() for all states: NORMAL makes the token in my slot; USE re-sends the token once and goes to RETRY; RETRY starts SEARCH polling from the successor address with 15 addresses left; each SEARCH timeout moves to the next address skipping self, and after all 15 goes to SOLE; NEWPOLL timeout passes the token to the old successor; SOLE sends one queued frame and polls the next address every 250 ms, then waits 27 ms in SPOLL. Also changed use_token() to count my token passes and, when my_tokens reaches 50, poll an address between me and my successor instead of passing the token directly.
This block 57 typed lines, so it costs 38 minutes (I am at about minute 78).
Expect next: rewrite handle() for poll replies and successor activity, and the tk_run() wait loop with one deadline timeout.
Feeling: confidence 3/5, frustration 2/5. The state names are clear to me but I am not sure yet whether the checker accepts reports sent while alone without a separate token frame.

BLOCK DONE

## Block 4, first full state machine run (~min 80)
Doing: rewrote handle() to accept POLL_REPLY from the polled address in SEARCH/NEWPOLL (make it successor, send token), to return to NORMAL when successor speaks in USE/RETRY, and to re-arm the silence deadline after any frame. Rewrote tk_run() to wait in one tk_bus_get with timeout deadline - now, update last_us on every byte, and call on_timeout() on wake-up.
Expect: build passes; retry, search, new-master, lost-token, sole and poll-rate should move from fail to pass (or give clearer errors).
Feeling: confidence 3/5, nervous 3/5. This is the first time all the parts run together.

## Block 4, results after four runs (~min 104)
Run 2 result: new-master passed, but retry/search/turn/token failed because (a) on POLL_REPLY I sent the token to the polled station but forgot to set successor to it, and (b) search started at the silent station instead of the next address. Also the sole-poll reply handler did not include ST_SPOLL.
Run 3 result (after setting successor, starting search at successor+1, and handling POLL_REPLY in SPOLL): 44/55, retry, lost-token, sole and token pass. Remaining failures:
- search poll after alone: I had search_left=14 and skipped the silent address, but the checker expects 15 polls (8..6, then 7 last), so the 250 ms sole poll was judged a late search poll.
- turn/ignores: when station 4 sent the long "embedded" noise frame, my ST_USE wait only cancelled on a valid frame from successor, so after 27 ms I sent a retry token while the bus was still busy (RX ... busy) and then a poll while busy.
- poll-rate was a consequence of the busy poll sequence.
Run 4 fixes: cancel USE/RETRY wait on the first received byte (successor started), set st=NORMAL and rearm silence deadline; search_left=15 starting after silent successor. Result: 22/22 checks, 55/55 points, verdict pass.
Feeling: confidence 5/5, relief 5/5. The protocol is now clear to me: every wait is a deadline from last bus activity, and a frame starting on the bus cancels the wait even if its length is too big for tk_rx_byte to keep.
Next: write feedback.json as the harness asks.

BLOCK DONE
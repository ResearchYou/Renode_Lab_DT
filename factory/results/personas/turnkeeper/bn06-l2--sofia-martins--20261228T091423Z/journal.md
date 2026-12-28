# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md and firmware. I write down the two level-2 formulas first.

Equations I note before coding:
- next(a,self): a <- (a+1) mod 16; if a == self then a <- (a+1) mod 16. Matches (self 3): 4->5, 15->0, 2->4.
- slot(self) = 500000 + 10000*self microseconds. Matches 2->520000, 3->530000, 4->540000.
- retry/search wait: I will choose the middle of 25..30 ms, 27 ms = 27000 us (limit 18..42 ms checked).
- slow request cutoff point >= 0x80 (128), reply postponed limit 250 ms.

Ambiguities/undefined things I notice:
- The statement says R1..R9 are "repeated in short below", but I only see the R10..R17 table; frame format and level-1 rules are in code comments/headers only.
- TK, MS/TP, EV, slot time, CRC are not defined in this file. I know CRC only as a check value because tk_frame.c implements it.
- "Reply Postponed" frame payload is not specified (TK_POSTPONED=7 exists in the header, no data layout).
- "poll upwards from the silent station" could mean starting with the silent station or the one after it.
- R13 wording "Every 50 tokens, or oftener but not oftener than every 25" is contradictory in English; table says 16..70 accepted.
- R17 says wait in blocking call or sleep; Zephyr/RTOS terms are new to me, but tk_bus_get takes a timeout and tk_point_read sleeps.

Doing: filled in tk_next_address and tk_slot_us.
Expect: host suite (check) all green for these two.
Result: check says 24 of 24 passed. Good.
Feeling: confidence 3/5 (math ok), frustration 2/5 (undefined level-1 details).
Asked hint 1: it confirms tk_next_address/tk_slot_us first and says to list the deadlines: successor to start, polled station to start, own slot, next turn when alone.
Next block: design the waiting loop as separate deadlines (one for token retry/search, one for silent-bus token, one for alone reports) and write turnkeeper.c; keep slow tk_point_read out of the bus thread.

## Block 2, start (~min 20)
Writing down the timing design before editing:
- States: PASSIVE (no token), TOKEN_WAIT (waiting 27 ms after my token to successor), SEARCH_WAIT (27 ms for a polled address).
- Retry: first timeout resends token once and waits 27 ms again; second timeout starts polling.
- Search: poll successor, then tk_next_address upward; if full cycle with no answer I am alone, so send one queued report + token and repeat (report gap ~459 ms < 600 ms, each poll 27 ms < 300 ms).
- Silent bus: in PASSIVE, deadline = last bus byte + tk_slot_us(self), then send token as first byte.
- Slow requests: spawn a worker thread per slow point; main thread sends Reply Postponed immediately, workers push results to a ready queue (irq_lock protected), sent with token before reports.
- Between-poll: count tokens I send; every 20 tokens poll next address strictly between self and successor, rotating p_cursor; 14*20=280 < 300 tokens.
Doing: added state globals, result queue, slow_worker and start_slow; send() now timestamps last_bus_us.
Feeling: confidence 2/5, code not complete or compiled yet, but maths/timers clear.
Next: send_token/search/poll-between helpers and the new tk_run loop.

## Block 3, (~min 55)
Doing: wrote send_token, send_with_token (pending slow reply first, then report), next_between and poll_between (poll target, wait 27 ms for TK_POLL_REPLY).
Note: hit the 60-line block allowance at first (65); shortened next_between and moved `retried = 0` out to callers to fit exactly 60. That surprises me: the editor cap stops before run-twin, so I had to trim.
Math check for poll rotation: interval 20 tokens, at most 14 addresses between self and successor -> 280 tokens, under 300.
Feeling: confidence 2/5, frustration 3/5 (line cap and not able to compile yet).
Next block: update use_token, request, handle, and the timeout loop in tk_run.

## Block 3, (~min 55)
Doing: wrote send_token, send_with_token (pending slow reply first, then report), next_between and poll_between (poll target, wait 27 ms for TK_POLL_REPLY).
Note: hit the 60-line block allowance at first (65); shortened next_between and trimmed to fit exactly 60. While trying to also edit use_token/request/handle in this block I went over again, so I put those back to the level-1 versions to do next block. The file does not compile yet (use_token still calls old send_queued).
Math check for poll rotation: interval 20 tokens, at most 14 addresses between self and successor -> 280 tokens, under 300.
Feeling: confidence 2/5, frustration 3/5 (line cap, still no run).
Next block: update use_token, request, handle; then begin_search/on_timeout/tk_run.

## Block 4, (~min 95)
Doing: updated use_token (retried=0, send slow/report first, poll between every 20 tokens, send token), request (fast reply in main thread; slow -> TK_POSTPONED and worker thread), handle (token clears wait, TK_POLL_REPLY during search makes sender successor), and added begin_search.
For TK_POSTPONED I guessed header-only frame (len 0): in MS/TP-style type 7 Reply Postponed carries no data; the statement did not define it.
Typing counter: 30 lines this block, 20 minutes.
Feeling: confidence 2/5, still cannot run the twin until tk_run timeouts are written.
Next block: on_timeout + tk_run with deadline waits; then compile/run.

## Block 5, (~min 115)
Doing: added on_timeout (retry token once at 27 ms, then search; full search cycle -> send report+token and restart) and rewrote tk_run with three deadline cases (PASSIVE silence slot, TOKEN_WAIT 27 ms, SEARCH_WAIT 27 ms), blocking in tk_bus_get with K_USEC so processor sleeps.
Expect: build succeeds; first twin run will tell which checks pass. I am unsure about Reply Postponed data (sent len 0) and whether search should start at successor or next address.
Feeling: confidence 2/5, nervous about first run.
Result run 1: 52/55, only one check failed: search began at silent station 6 with address 6, it begins at 7. So "poll upwards from the silent station" meant start at next address, not at it. Postponed len 0 and deferred passed! idle 2%.
Doing: change begin_search to start at tk_next_address(successor, self).
Expect: search green, all 22 checks pass.
Result run 2: still search fails: "your token at bus.log 15217958 goes to station 6, but no successor has answered your search yet." This is after killall (14.75 s): my full search cycle with no answer sent a token to old dead successor 6. The grader wants no token until someone has answered the search poll.
Doing: when a full search cycle finds nobody, send one queued report (data) then restart polling at search_start, no token to dead 6. Polls stay 27 ms apart (<300 ms) and reports ~405 ms apart (<600 ms); when new master answers poll it gets token.
Expect: search token timing fixed, sole still passes.
Feeling: confidence 3/5, frustration 2/5 (wording "first station that answers is your successor" means no token before an answer).
Result run 3: PASS, 55/55 points, 22/22 checks, 20/20 task progress, idle 2%. All checks green including search, postponed, deferred, sole, poll-rate, idle.
Feeling: confidence 5/5, relief. Session passed at minute ~144.
Language clarity feedback: the statement says R1-R9 are "repeated in short" but they are not actually in problem.md; TK/MS/TP/EV/slot/CRC unexplained; Reply Postponed payload format not stated (I guessed header-only); "poll upwards from the silent station" meant start at the next address after it, not at it; R13 phrase "Every 50 tokens, or oftener but not oftener than every 25" is confusing.

BLOCK DONE
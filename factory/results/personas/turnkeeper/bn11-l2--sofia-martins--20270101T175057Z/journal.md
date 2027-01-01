# Journal of Sofia Martins

## Block 1, start (min 0)
Reading problem.md and renode/README.md carefully. Terms I had to look up / that are not defined in this level-2 statement: MS/TP, BACnet, CRC, reflected polynomial, R10–R17 abbreviations ("R" = requirement), "successor", "poll", "slot". The statement says level 1's definitions are assumed, but I was not given the level 1 text, so for the codec CRC I am trusting the given level-1 implementation in tk_frame.c.

What is clear from the tables:
- tk_next_address(a, self): increment modulo 16, skipping self. Example self=3: 4->5, 15->0, 2->4 (skips 3).
- tk_slot_us(self): 500 ms + 10 ms per address = 500000 + 10000*self us. Examples: 2->520000, 3->530000, 4->540000.

Plan for the block: write just these two pure functions, run `check` to see the host suite. Then design the level-2 behaviour in turnkeeper.c on paper (equations) before touching it.

## Block 1, before check
Doing: implemented tk_next_address as n=(a+1)&15, if n==self then n=(n+1)&15; tk_slot_us as 500000u + 10000u*self.
Expect: host tests for the two functions pass (all 25? cases), no other checks yet.
Result: 24 of 24 passed with `check`. The two pure functions are done.

## Block 1, design notes for turnkeeper.c (no code yet)
Equations/timers from the table (taking the middle of each aim range):
- slot(self) = tk_slot_us(self) = 0.5 s + 0.01 s * self. At address 3 that is 0.53 s.
- usage wait T_wait = 26 ms (aim 25-30 ms, accepted 18-42 ms).
- poll interval T_poll = 26 ms (aim 25-30 ms, accepted 18-42 ms).
- poll period in tokens: every 25 tokens (accepted 16-70; "not oftener than every 25").
- alone: report within 600 ms, poll at least every 300 ms, new master gets token within 7 s.

States I think I need:
- NORMAL: I do not hold the token and my successor is known. Any received byte updates last_activity. If now - last_activity >= slot(self), send a token to successor (R10), enter WAIT_SUCC.
- WAIT_SUCC: I just sent a token to successor. If any byte arrives, back to NORMAL (successor started / bus alive). If 26 ms pass with no activity: resend token once, enter WAIT_SUCC2. If that also times out: search, start at tk_next_address(silent_successor, self).
- SEARCH: send POLL to candidate, wait 26 ms. On POLL_REPLY from candidate: successor = candidate, send token to it, WAIT_SUCC. On timeout: candidate = tk_next_address(candidate, self); after 15 unanswered polls (the 15th is the silent successor, as in the example 6..15,0,1,2,4,5) enter ALONE.
- Candidate poll during NORMAL: counted in tokens used by me. When count reaches 25, choose one address strictly between self and successor (cursor), send POLL and wait 26 ms: reply -> successor = responder, send token to responder (WAIT_SUCC); timeout -> send token to old successor (WAIT_SUCC). I must be careful that the token counter and cursor behave sanely when successor changes.
- ALONE: never send a token frame. Cycle POLL through all 15 other addresses, wait 26 ms each; send queued data (postponed answer before report) regularly so a report leaves within 600 ms; if a station replies to a poll, it becomes successor and gets the token, go WAIT_SUCC.

Open wording doubts for later (maybe ask a hint if stuck):
- Does "successor does not start" mean any bus byte or specifically a frame from the successor? I will use any received byte as bus activity.
- In ALONE, how often may I send reports? I will send at most one queued frame per poll cycle (~26 ms), which should satisfy 600 ms and not flood.
- Undefined abbreviations: MS/TP, BACnet (not explained in this statement; assumed from level 1).

Feeling: confidence 3/5 on the maths/timers, 2/5 on C plumbing and Zephyr timeouts. Frustration 2/5 (several acronyms not defined).
Next block: rewrite turnkeeper.c with the state machine, keeping the level-1 reader/outbox logic.

## Block 2, editing turnkeeper.c (min 20)
Doing: added state constants (ST_NORMAL, ST_WAIT_SUCC, ST_WAIT_SUCC2, ST_POLL, ST_ALONE) and poll modes, WAIT_US = 26000, last_bus_us updated on every send, and helper functions send_token, start_poll, candidate_between, reset_cursor, start_search, enter_alone.
Expect: not wired into use_token/handle/tk_run yet, so behaviour is still level 1; next block adds timeout(), poll_reply(), the new use_token and the main loop.
Feeling: confidence 3/5. Typed 46 lines this block (over my 30-line pace, harness says the block costs about 30.7 minutes). C plumbing is slow for me.
BLOCK DONE

## Block 3, more turnkeeper.c (min 51)
Doing: added poll_reply (respond to poll: new successor gets token; in ALONE send queued first), timeout (retry once, then search 15 addresses, alone; NORMAL silence -> send token), and new use_token (count tokens, send queued frame, poll a candidate between self and successor every 25 tokens).
Expect: still not wired into handle and tk_run, so compile not meaningful yet. Typed 54 lines, block cost about 36 minutes.
Feeling: confidence 3/5, a bit worried about timing of the receive loop and whether any byte really means "successor started".
Next: update handle for TK_POLL_REPLY, and rewrite tk_run with the wait-until-deadline loop.
BLOCK DONE

## Block 4, first full run (min 87)
Doing: added TK_POLL_REPLY handling (only when state ST_POLL and src matches poll_addr) and rewrote tk_run to sleep until the next deadline with K_USEC(left) instead of K_FOREVER. Any byte in WAIT_SUCC/WAIT_SUCC2 returns state to ST_NORMAL.
Expect: build succeeds; host tests already 24/24. The simulation may pass retry/search/new-master/sole or fail on timing/state bugs.
Before run: journal entry (no code changes after check).
Result: 20 of 22 checks pass; 49 of 55 points. Only `new-master` and `turn` fail: at 3763458 station 6 answered my poll, but my token at 3763473 went to 8. In poll_reply I only updated successor when poll_mode != P_NORMAL, so a new master answering an ordinary candidate poll did not become successor. That also breaks the level-1 turn check.
Feeling: confidence 4/5, frustration 2/5 at my own one-line logic slip; everything else (retry, search, lost-token, sole, poll-rate, idle, postponed, deferred) is already green.
Doing now: make poll_reply always set successor = poll_addr (not only for search/alone).
Result: run 2 passed all 22 checks, 55/55 points, 20/20 task progress, idle 2%. Both previously failing checks (`new-master`, `turn`) are now green.
Feeling: confidence 5/5, relieved; frustration 1/5. The sim was busy for 7 minutes (not counted) so I was nervous waiting, but the fix was the exact one-line logic error.
Note for feedback: the level-2 statement relies on level-1 definitions (CRC, reflected polynomial, MS/TP, BACnet) that were not attached in this workspace, and several abbreviations (MS/TP, R14/R15 wording) are not redefined here. The timing tables were clear and the check order helped.
BLOCK DONE
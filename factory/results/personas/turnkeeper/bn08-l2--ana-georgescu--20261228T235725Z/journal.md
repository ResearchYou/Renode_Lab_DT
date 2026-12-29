# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem and all starter files. Level 1 is a clean synchronous handler on a Zephyr msgq; level 2 needs real timers. I added tk_next_address/tk_slot_us and rewrote tk_run as a small state machine (IDLE, ACK/retry, SEARCH, POLL, ALONE) with deadlines computed from tk_now_us() and blocking k_msgq_get with K_USEC timeouts, so the CPU sleeps while waiting. Tokens poll an address between self and successor every 25 tokens; search starts at the silent successor itself; alone mode polls round-robin and drains the outbox. Curious whether the grader expects search to start at the silent station or after it, and the 25-token poll interval worst-case latency.

Now running the host test `check` first.
Result: check green, 24/24. The host suite is trivial for level 1 and the two new pure functions; nothing exercises my state machine yet.
Feeling: confidence 3/5. The timeout logic is on paper only; I expect one or two checks to fail, probably successor-search start address or the poll/retry tolerances.
Next: `run-twin` for the level 2 scenario.

## Block 1, run 1 (~min 36)
Result: 18/22 checks, 43/55 points. Search failed because I polled the silent station 5 itself; the grader wants the search to begin at 6 (next after the silent station). The two identity checks (ignores / send-only-when-your-turn) failed at 735502: our node retransmitted its token 27 ms after a corrupt `badhdr` frame from station 5, because my ST_ACK state only cancelled the retry on a *valid* frame, not on any bus byte. The token-to-successor check failed at 1694588: same root cause cascaded — the bad/cut frames near 1536 ms and 1585 ms made me search, and the search found station 8 while station 5 was still alive, so I wrongly became 8's predecessor.
Fix applied: search starts at tk_next_address(successor, self) and checks 14 addresses; any received byte in ST_ACK cancels the wait and returns to ST_IDLE. (Note for later: I extended the timeout grace for partial frames; the `cut` frame at 1536 ms sat half-received, which made the retry 18 ms late — worth watching if retry timing fails.)
Feeling: confidence 4/5, mildly annoyed that the first search wording was ambiguous but the error message was explicit.
Next block: rerun the twin on the fixed code.
BLOCK DONE

## Block 2, run 2 (~min 36)
Doing: rerun with search starting after the silent station (14 polls) and ST_ACK cancelled by any bus byte. Expect search to pass and the cascade at 735 ms/1694 ms to be gone.
Running `run-twin`.
Result: 21/22, 52/55. Only search still fails, now on the *last* poll: after polling 6 the checker expects 7 (the silent station) next, not my reset to 4 in alone mode. So the search order is a full 15-step sweep starting at next(silent) and finishing with the silent station itself. I changed search_left from 14 to 15. Everything else is green, including ignores/turn/token and sole.
Feeling: confidence 5/5; this is a one-number fix.
Next: rerun `run-twin`.
Result: 55/55, 22/22 checks, verdict pass. Search now sweeps all 15 non-self addresses starting after the silent station and ending back at it; everything else stayed green.
Feeling: confidence 5/5, satisfied. This is a solid lab; the twin is honest about what it grades and the bus log is very readable. The main ambiguity was the successor-search order (starts after the silent station, wraps the full ring, ends at the silent station).
Next: write feedback.json.


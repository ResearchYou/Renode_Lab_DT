# Journal of Cristian Neagu

## Block 1 (~min 15)
Doing: skimmed problem, filled in tk_next_address and tk_slot_us in tk_frame.c (source: problem.md "What you write"). Both were basically one-liners from the examples.
Expect: host tests green.
Result: `check` says 24 of 24 passed. Started sketching the level 2 state machine in turnkeeper.c but only had 100-line budget for the block, so saved it for next block instead of half-typing it.
Feeling: confidence 3/5, frustration 2/5 — the level 1 code is readable, but six new checks and the async timing look like a lot for one sitting.
Next: rewrite turnkeeper.c with retry/search/alone/poll state machine, keep it compact.
## Block 2, run 1 (~min 60)
Doing: added a single-thread state machine to turnkeeper.c: timeout-based token retry at 28 ms, search polling from successor+1 around to successor, periodic poll every 25 tokens, and alone mode polling/reporting every 250 ms without sending tokens (source: problem.md R10-R13, R16).
Expect: build compiles; maybe retry/search pass, later checks may still be red because I'm guessing at the poll-address rule and timing.
Result: 18/22 checks pass, 44/55 points. Red: poll-rate (0 tokens between polls at 0.66 s), ignores/turn (sent token at 481006 right after a baddata frame), reply (request for point 98 from station 9 never got its value). Looking at bus.log around 585577: station 6 sends a 300-byte long frame; my node retries its token every 28 ms while those bytes are still arriving because I only treated a *valid parsed* frame as "successor started", not raw bus activity. That also made me poll mid-frame and probably tangled the bus around the request at 703103.
Feeling: confidence 3/5, frustration 3/5 — most checks green; the failure is a clear "any byte means successor woke up" bug.
Next: in WAIT1/WAIT2, any received byte should cancel the retry timer and go back to LISTEN; then rerun.
## Block 3, run 1 (~min 65)
Doing: any received byte while waiting for the successor now cancels the retry timer and returns to LISTEN (source: bus.log 585577 long frame + report ignores/turn/poll-rate).
Expect: no more token/polls in the middle of the 300-byte frame; retry/search/lost-token still pass; the point 98 request can be parsed and answered.
Result: all 22/22 checks pass, 55/55 points, verdict pass. The 4 reds were indeed one root cause: bus activity didn't cancel my successor-retry timer.
Feeling: confidence 5/5, frustration 1/5 — one-line-ish fix turned it green. Fun loop, though the long 300-byte frame and timing windows were the only real head-scratchers.
BLOCK DONE


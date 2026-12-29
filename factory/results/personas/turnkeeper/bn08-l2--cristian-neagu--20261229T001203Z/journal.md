# Journal of Cristian Neagu

## Block 1 (~min 34)
Did the two pure functions from the table (source: problem.md "What you write"), ran the twin once, all the level-1 checks still green. Then ripped out the forever blocking loop in turnkeeper.c and hacked in a state machine: retry token after 27 ms, search polls every 27 ms, slot timer from last bus byte, periodic poll every 20 tokens, and a solo loop that keeps polling and sends queued reports. Spent way too long trimming lines to fit the typing meter.
Expect: retry/search/new-master/lost-token/sole start passing.
Feeling: confidence 2/5, frustration 3/5. State machine is a lot of guesses about what counts as "successor started".

## Block 1, run 2 (~min 34)
Result: 4 new checks green (new-master, lost-token, sole, poll-rate), but retry says I sent token to 6 a third time and search says I gave the token to 6 without an answer. Also turn broke: sent data while station 6 could still start.
Did: in the alone loop, stop sending tokens to the dead old successor; send queued report + token to myself instead, and only poll other addresses. (source: report error wording)
Expect: retry/search/turn go green.

## Block 1, run 4
Result of run 3: still 3 failing. Retry now complains token to self sent again after 100 ms (wants retry in 18-42 ms). Search says token to self before a search answer. Turn says data sent while token to self was pending.
Did: search now starts at the silent successor itself, and the alone loop follows the same token/retry/search cadence (token to self, retry to self 27ms later, then full search), sending a queued report with the token each cycle.
Expect: all three finally green.

## Block 1, run 4 result
Result: 21/22! Only search fails: "search after silent station 5 begins with address 5, it begins at 6." So my first poll must be the address after the silent station, not the silent one. Reverted that one line.
Feeling: confidence 4/5, frustration 1/5. Almost there.
BLOCK DONE

## Block 2, run 5
Did: first poll after silent station was right with next address (source: run 4 error), so changed back to tk_next_address. Run 5: search still fails, "your token goes to station 4, but no successor has answered your search yet." I kept polling all 15 addresses wrapping past my own address. I think search should stop when the next address upwards is me (I become sole holder). Changed the stop condition to (search_addr+1)&15 == self.
Expect: search green, 55/55.

## Block 2, run 6
Result of run 5: stopping at self broke turn too ("sent token to 3 without the token"). So search really does scan all 15 others skipping self. When alone after that, instead of sending a token to myself I'll just keep the token, send queued data frames every ~100ms and keep polling one address every ~200ms.
Expect: no stray token, search stops complaining, sole still green.

## Block 2, run 7 result
Result: 55/55, all 22 checks green! Being alone just means I keep the token and send my queued reports every ~100ms while still polling one address every ~200ms; no token to self needed.
Feeling: confidence 5/5, frustration 0/5. Pizza time.
Next: done.
BLOCK DONE
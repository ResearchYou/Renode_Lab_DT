# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md for the TODO list (source: problem.md "Your TODOs"). Three stubs to fill: twohand.c, valvemon.c, crossmon.c. Pattern is clear from the headers. Wrote all three in one go: twohand tracks first press time and requires both released after a stop; valvemon compares spool switch to command with a >30 ms timer and reset edge; crossmon builds/checks XSTATE with conn id and tracks conflict/silence >20 ms. Expect sample suite mostly green. Feeling: confidence 3/5 because the subtle exact-boundary cases (30/50/500 ms) are easy to mess up.
Result: check passed 21/24. Twohand and valvemon checks all green; the 3 fails are crossmon because I reverted it to the stub to stay inside the 100-line block allowance.
Feeling: confidence 3/5. Annoyed that I wrote 154 lines in one go and the block now costs 38.4 minutes; should have split it. At least twohand/valvemon look solid.
Next: implement crossmon.c next block.
BLOCK DONE

## Block 2, start (~min 38)
Doing: wrote crossmon.c compactly this time: build XSTATE with pg_xstate_build, rx checks len/CRC/seq and resyncs after a wrong sequence, compare tracks >20 ms conflict and silence and latches until reset edge.
Expect: all 24 sample checks green now.
Feeling: confidence 3/5, wary of exact 20 ms boundaries and reset behavior.
Result: check 24/24 pass. All sample checks green.
Feeling: confidence 4/5, going to spend a twin run to see if the real checks agree.
Result: run-twin passed all 17/17 checks, 100/100 points on seed 1268415837. Great, done in one real run.
Feeling: confidence 5/5, relieved; the watch-the-first-fail loop worked out.
Next: none, session passed.
BLOCK DONE


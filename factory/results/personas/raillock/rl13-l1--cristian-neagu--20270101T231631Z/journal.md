# Journal of Cristian Neagu

## Block 1, start
Skimmed problem.md route table. Wrote the four pure functions from the table: section masks for each route, points normal/reverse by route, admits checks owned bits, aspect checks point detection then admits. Expect host tests green.
Feeling: confidence 4/5, frustration 1/5. Straight table lookup.
Result: check 24 passed, 0 failed. Pure functions done.
Next: write raillock.c state machine for answers, drives, timeout, signals, locks and release.
## Block 2, run 1 (~min 20)
Wrote raillock.c scanning every 10 ms: request answer, conflict/occupancy refusal, point drive to needed position stopped on detection, 6 s fail timeout, green only when proved and not passed, red on first section occupancy, locks union, release together when destination occupied then leaves.
Expect: build green; hopefully most run checks green on first try.
Feeling: confidence 3/5, frustration 2/5. Not sure about subtle timing around release and passed.
Result: run 1 = 16/24, 8/11 checks. build, host 1377/1377, run-completes, points, aspect, lock, release all green. Red: answers/grant because request 3 route 8 was refused while P1 was driving for route 1; safety because train 2 stuck.
Found it: my "point driven for another route" refusal checks any drive, but route 8 needs P2 and route 1 is only driving P1. Should only refuse when same point is being driven.
Feeling: confidence 4/5, frustration 2/5. Silly broad condition, easy fix.
## Block 3, run 2 (~min 60)
Changed the refusal check to only refuse when the same point is being driven for another route (route 8 needs P2 while route 1 drives P1).
Expect: request 3 route 8 accepted, train 2 gets out, 24/24.
Feeling: confidence 4/5, frustration 1/5.
Result: run 2 = 24/24, 11/11 checks. All green.
Feeling: confidence 5/5, frustration 1/5. Nice, fixed in one line and the loop was fast.
BLOCK DONE


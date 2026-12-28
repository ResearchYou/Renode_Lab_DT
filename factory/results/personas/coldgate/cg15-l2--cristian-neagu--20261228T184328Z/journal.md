# Journal of Cristian Neagu

## Block 1, before run 1 (~min 15)
Took the starter and rewrote the TODO parts in gateway.c: per-client bounded queue (size 4) with `0x06` when full, round-robin picker between clients, reserved units 248-255 get `0x0A` right away, proto != 0 skipped, bad length closes just that client, unit 0 sent once as broadcast with 100 ms rest and no answer, and queues cleared on close. Left transact's flush-before-send so late replies don't leak.
Expect: build and host tests green, queue/broadcast/bad-requests hopefully green, level 1 checks still green.
Feeling: confidence 3/5, rushed but the pattern was obvious. Next: run-twin and look at first red check only.

## Block 1, after run 1 (~min 20)
Result: 40/40, 18/18 checks, all green on the first run. Queue, broadcast and bad-requests all passed, and the level 1 checks stayed green. The loop took ~2 minutes including reading problem.md.
Feeling: confidence 5/5, great. Pizza time. Fastest lab win ever.
Next: nothing, done.
BLOCK DONE
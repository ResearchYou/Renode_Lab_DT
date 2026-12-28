# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 0)
Read the starter gateway.c first (as usual), then skimmed problem.md and renode/README.md.
Starter is a plain single-thread poll loop with transact() and serve(); the TODOs are all in gateway.c.
Doing: added a per-client queue of size 4 (struct req), parse all complete ADUs from each client's receive buffer, answer reserved units 248-255 with 0x0A at once, skip proto != 0, close on mbap_parse negative, answer full queue with 0x06, round-robin q_next between clients, unit 0 as a blind broadcast with 100 ms bus rest, and per-client drop clears buffer and queue so reconnect starts clean. wait_bus() now enforces broadcast rest and flushes stale bytes before every request.
Expect: build + native tests green; queue, broadcast, bad-requests hopefully green. I wrote it all in one go, no STM32 HAL here so the Zephyr sockets are the only new-ish part.
Feeling: confidence 4/5, annoyance 2/5 (wish there were a normal compiler button and no line-count meter; 131 lines typed is basically one sitting).
Next: run-twin and read the report.

## Block 1, after run 1 (~min 38)
Result: 18/18 checks, 40/40 points, task 3/3 — first build, all green including queue, broadcast, bad-requests and native tests 78/78.
Feeling: confidence 5/5, satisfaction high. Honestly I expected to debug the socket close/reconnect path at least once. The Zephyr socket API is close enough to POSIX that it was not painful; the only thing I had to be careful about was the line-typing meter and blocking 100 ms after a broadcast.
Next: done already. Would have liked to see a version without the line budget, but whatever.

BLOCK DONE


# Journal of Andrei Ionescu

## Block 1, run 1 (~min 33)
Did: wrote the level 2 gateway.c changes in one go — per-client bounded queue (4), feed() parsing
whole ADUs (skip proto!=0, 0x0A for 248-255, 0x06 on full queue, close only that connection on bad
length), round robin one transaction per poll round, broadcast on unit 0 with 100 ms rest and no
reply, drop() clears socket, buffer and queue.
Expect: queue/broadcast/bad-requests green, level 1 intact.
Result: 40/40, 18/18 checks, 3/3 task, all green on the first run. Seed 783974478.
Feeling: confidence 5/5, annoyance 1/5. Honestly the Zephyr socket API is the same BSD-style stuff
as POSIX, the toolchain just took 100 s to run a 60 s simulation, which is slow compared to a
ST-Link flash. The whole thing is basically a C state machine; in industry I'd still want a proper
RTOS task split instead of one big poll loop, but for a gateway this is fine.
Next: nothing left at level 2. Done.
BLOCK DONE


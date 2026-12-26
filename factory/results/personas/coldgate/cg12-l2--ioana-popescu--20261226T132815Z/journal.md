# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom and the starter `gateway.c`. It's level 1 already working; I need TODO 12 to 16. Queue sounds hardest, so I'll start with the small header checks, reserved units and broadcast, copying the existing transact/exception style.

Plan: in `serve`, handle bad protocol (skip), reserved units 248-255 with 0x0A, and unit 0 broadcast with a 100 ms rest. Run the twin to see where I am.

## Block 1, run 1 (~min 20)
Doing: added `send_exc`, reserved unit 0x0A, broadcast frame + 100 ms wait (source: problem.md sections 2-3 and TODO comments).
Expect: reserved/broadcast/bad-requests green, queue still red.
Result: 17 of 18 checks green, only `queue` fails: `pipe_other: 2 REQ lines of the other client's pipeline (limit 1)`. Good progress, the starter loop already serves requests one at a time but no real queue/round robin.
Feeling: confidence 3/5, frustration 2/5. "Queue" is the only part left, and I haven't touched it yet.
Next: implement the bounded per-client queue and round-robin in the next block.
BLOCK DONE

## Block 2, run 2 (~min 60)
Doing: rewrote `gateway.c` with a 16-slot queue per client (`qitem`), `enqueue` parses whole ADUs and sends 0x06 when full, and the main loop serves one request per poll in round-robin order (source: TODO 12, problem R18/R19). I squeezed lines so it fits the block allowance.
Expect: `queue` should pass now, all 18 checks green.
Feeling: a bit proud of the queue but worried I compressed too much and made a typo. Confidence 2/5.
Result: all 18 checks pass, 40/40 points, queue fixed. Simulated 60.5 s.
Feeling: very relieved, confidence 5/5, minor frustration 2/5 about the 50-line block allowance making me squash code.
Next: done.
BLOCK DONE
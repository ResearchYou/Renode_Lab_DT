# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first (tk_frame.c/turnkeeper.c stubs, tk_io.c, header), then the problem statement. This is BACnet MS/TP-like stuff, CRC-8/CRC-16 and token passing. Wrote the whole codec and the node in one go: CRC tables by XOR/shift, frame builder, a resync-capable receiver with 60 ms silence drop, and for slow points I send Reply Postponed then spawn a Zephyr thread per read so tk_point_read's 300 ms sleep doesn't stall the bus thread. On token I send one ready slow reply or one outbox report, then pass the token. Host sample tests: 18/18 PASS.

Expect: frame-check/ignores/token/poll/reply/postponed/deferred/outbox mostly green; maybe timing or idle issues.
Feeling: confidence 4/5, annoyance 2/5 (why does typing cost me 40 minutes because I wrote both files at once? whatever). Next: run-twin.

## Block 1, run 1 (~min 40)
Doing: ran the twin on the full implementation.
Result: all 16 checks green, 38/38 points, 2% CPU load, level-1 pass on the first run.
Feeling: confidence 5/5, satisfaction 5/5. Zephyr threads with static stacks worked like I expected; the CRC and state machine were straightforward once decoded.
Next: done, unless the harness wants feedback.json.

BLOCK DONE


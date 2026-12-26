# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md carefully. I wrote down the header layout: MBAP is 7 bytes
(tid 2, proto 2, length 2, unit 1), big-endian; length = 1 + PDU length, valid
2..254 (length 0,1,>254 closes only that connection). PDU is 1..253 bytes,
function code first. RTU frame = unit + PDU + CRC16 low byte first, CRC start
0xFFFF polynomial 0xA001.

Timing notes: silence before request 2.5 ms, T3.5=1.75 ms ends RTU frame,
response timeout 300 ms reference (starter uses 200 ms and passes R7), late
reply arrives 600 ms, late_repeat at 1.2 s. Broadcast must rest >=100 ms.
Queue bounded 4 or 16; I choose 4 (4*260*2 bytes, fits; pipe8 gets 4 replies
and 4 immediate 0x06).

Rules I extracted for the new code:
- per client own rx buffer + bounded FIFO queue; poll both; parse whole ADUs
  only, leave partial request in that client's buffer (stall).
- queue full -> send exception immediately (func|0x80, 0x06), no bus.
- unit 0 -> one RTU frame on bus, no wait, no TCP response, sleep 100 ms.
- unit 248..255 -> immediate exception 0x0A, no bus.
- proto != 0 -> discard ADU, no response, continue parsing next ADU.
- length invalid -> drop only that client (fd=-1, len=0, clear queue).
- round robin one queued request at a time, polling with timeout 0 while
  queues non-empty so the other client's new request is seen before next pick.
- transact already does rs485_flush() before sending -> handles stale late
  bytes (R15).
Ambiguities noted: "RTU"/"MBAP"/"ADU" are in the glossary, but "SCADA" is
never expanded; I assume it is just the name of one client. "hold 30 ms" in
reconn_bus is not clearly defined (hold what?), I assume the client waits
after the reply before closing.

Feeling: confidence 3/5, wording is dense but the tables help.
Next: edit gateway.c structures and queue helpers in small pieces so I stay
within the typing allowance.

Update: added QSIZE=4, struct request, queue fields per client, q_clear,
q_push, q_pop, send_exception (0x06/0x0A helper), consume. drop() now clears
the queue too. Typed 57 lines, so the block costs 38 min. Not built yet; the
old serve() still uses the direct path, so the file should not be run until
parse_client/serve_one/main loop are replaced.
Feeling: confidence 3/5, worried about staying under the typing allowance.
BLOCK DONE

## Block 2 (~min 38)
Doing: replaced the starter serve() with parse_client() and serve_one().
parse_client loops over whole ADUs: invalid length drops only this client,
proto!=0 consumes with no answer, reserved unit >=248 sends 0x0A at once,
otherwise pushes to the client queue; if the queue is full sends 0x06 at once.
serve_one handles unit 0 by sending one RTU frame and sleeping 100 ms, no TCP
reply; otherwise transact() and 0x0B on failure, as in the starter.
Typed 44 lines -> block costs 29.3 min.
Expect: not run yet because gateway_run still calls the removed serve(); need
to rewrite the main loop with round robin and timeout 0 polling.
Feeling: confidence 3/5. The queue logic is clear in my head, but I must be
careful that polling happens between transactions or pipe_other will wait.
Next: rewrite gateway_run loop.
BLOCK DONE

## Block 3 (~min 67)
Doing: rewrote gateway_run: poll timeout 0 while either queue has a request
(so new bytes from the other client are read between bus transactions),
recv into the per-client buffer and parse_client on each read, accept into a
free slot clearing its buffer/queue, then serve at most one queued request in
round-robin order starting after `last`.
Typed 26 lines (20 min). Ran the twin once (run-01, seed 1136206378).
Result: PASS everything on the first run: 18/18 checks, 40/40 points, task
3/3. All level 1 checks held, and late-reply, stalled-client, reconnect,
queue, broadcast and bad-requests all green.
Feeling: confidence 5/5, very relieved. I was most unsure about polling
between transactions (R19) and the 100 ms broadcast rest; putting the timeout
to 0 while busy and sleeping 100 ms after the broadcast frame seems to match
the rule literally.
Next: write feedback.json when the harness gives the schema.
BLOCK DONE


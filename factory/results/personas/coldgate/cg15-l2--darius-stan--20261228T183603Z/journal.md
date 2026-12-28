# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed problem.md: it's level 1 code, I need queue per client, reserved units 248-255 -> 0x0A, unit 0 broadcast with 100ms rest, bad proto/length. Looks like a lot but the existing code already does transact and poll. I'll add per-client queues and do it in pieces so I don't retype the whole file.
Expect: compile later.
Feeling: confidence 2/5, frustration 2/5. First C firmware, lots of words.
Next: add queue fields and push/pop helpers.
Did: added struct req, per-client q[4] and q_push; drop clears queue. Hit the 20-line pace so stopping here.
Feeling: confidence 2/5, frustration 3/5. C is verbose, this is like 200 lines of Python.
Next: q_next round robin and parse/queue incoming requests.
Did: added q_next (round robin: last served client lets the other go next) and bcast (send unit 0, then sleep 100 ms).
Feeling: confidence 2/5, frustration 2/5. Still just typing, no run yet.
Next: handle_rx to parse all complete ADUs, answer 0x0A/0x06, skip bad proto, close bad length.
Did: wrote handle_rx. It loops over complete ADUs in the buffer, closes on negative parse, skips proto != 0, sends 0x0A for unit >= 248, 0x06 when q_push says full, otherwise queues.
Feeling: confidence 2/5, frustration 2/5. Lots of braces, copied the send pattern from starter.
Next: service_next pops round-robin request, broadcast or transact+send.
Did: replaced serve with service_next (pops queue, broadcast if unit 0, else transact + 0x0B on fail), hooked handle_rx after recv and round-robin drain loop; reset queue on accept.
Expect: build at least; queue/broadcast/bad-requests hopefully change.
Result run 1: 17/18 checks PASS! Only queue fails pipe_other: 2 REQ of pipeline started before the other client (limit 1). Hint says round robin. My loop drained all queued requests before polling the other socket again, so the other client's request sat unread in the socket.
Did: changed loop to serve ONE transaction per poll iteration, with poll timeout 0 when a queue is non-empty so new socket data is read between transactions.
Expect: other client's request gets queued after one transaction and wins round robin.
Next: run-twin.
Result run 2: ALL 18 checks PASS, 40/40, task 3/3! queue fixed, nothing broken.
Feeling: confidence 5/5, frustration 1/5. Cool sim, honestly less scary than the statement looked.
Next: done, write feedback.

BLOCK DONE

BLOCK DONE
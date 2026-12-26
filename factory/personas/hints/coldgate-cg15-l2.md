# Hint ladder: ColdGate, level 2

At least eight hints, from gentle to specific. The last ones name the function and the
mistake but give no code to paste.

## Hint 1: keep the level 1 loop working
Level 2 starts from the level 1 solution. Do not break the reply receiver, the bus silence or the exception codes while changing `gateway.c`; run both the sample quick check and a full run when you add each piece.

## Hint 2: a queue, not a direct call
The starter answers the first whole request it finds and blocks while the bus transaction runs. Level 2 needs each client's parsed requests kept in a bounded queue (4 or 16) and served one at a time in turn between the two clients. `q_push` adds, `q_next` takes the next client's request.

## Hint 3: busy is an answer too
When a client's queue is full, the request it just sent is not dropped and not sent on the bus: answer it at once with exception 0x06 (within 100 ms). A request answered 0x06 must never also appear on the bus later.

## Hint 4: round robin and order
Serving a client means taking one request from its queue, then moving to the other client, not emptying the first queue. Within one client the requests reach the bus in the order they arrived. `fifo_global` and `lifo_queue` are the usual mistakes: one shared queue lets a pipeline starve the other client, and a stack reverses the order.

## Hint 5: a stalled client is not a closed one
A partial ADU in one client's buffer is normal: keep polling both sockets and serve the other client while the first waits. Only a negative header (`mbap_parse` for length 0, 1 or over 254) or EOF closes a connection; a negative header closes only that connection, not both.

## Hint 6: closing cleanly
On EOF or error, close the socket, free its slot, clear its buffer and drop its queued requests. A slot that is only marked dead runs out of the eight network contexts before the eighth reconnect. A new connection must start with an empty buffer and must never receive the answer of the old one.

## Hint 7: late replies and flushing
A reply that arrives after its timeout stays in the RS-485 receive queue. Before every request, flush that queue so a late reply is not read as the next request's reply; the late repeat must get its own new value. Removing the flush in `transact` is the usual regression.

## Hint 8: unit 0 and the rest after a broadcast
Unit 0 is a broadcast: send its frame ONCE on the bus with `rtu_build`, expect no reply, send nothing to the client, and keep the next bus frame at least 100 ms later (the device turnaround, MB-SL says 100 to 200 ms). Waiting for a reply and answering 0x0B, or resting only 50 ms, are the common mistakes.

## Hint 9: reserved units and bad headers
Reserved unit ids 248 to 255 are answered `0x0A` at parse time and never reach the bus. An ADU with protocol id not 0 is skipped silently (not answered, not on the bus) and the next ADU in the same buffer is still processed. Do these checks before queueing; answering a reserved unit 0x0B or putting a wrong-length ADU on the bus is the usual mistake.

## Hint 10: the functions to change
The work is in `gateway.c`: `serve`, `parse_client` (if you split it out), `broadcast`, `service_sockets` and `gateway_run`. Replacing `transact`'s wait with a blocking second `recv` is the mistake that breaks `stalled-client`; keeping `serve` synchronous is what breaks `queue`. Read your poll timeout and your flush call first.

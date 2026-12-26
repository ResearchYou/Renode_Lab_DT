# Hint ladder: ColdGate

Level 1 is hints 1 to 10, level 2 is 11 to 20 (docs/hints-l1.md and docs/hints-l2.md of coldgate/scenario 0fd35b1a).


At least eight hints, from gentle to specific. The last ones name the function and the
mistake but give no code to paste.

## Hint 1: start with the pure functions
Nothing on the board works until the four files compile and the host suite passes. Begin with `crc16_modbus` and run `bash /workspace/firmware/tests/run.sh` after each change; it takes a second.

## Hint 2: the checksum that is sent low first
The Modbus CRC starts at `0xFFFF`, shifts right through the reflected polynomial `0xA001`, and is written low byte first. If the devices reject every frame, check the byte order of the two CRC bytes before you check the polynomial.

## Hint 3: reading the MBAP header
The length field counts the unit byte plus the PDU, not the PDU alone. `mbap_parse` wants three answers: `0` when fewer bytes than the header or the whole ADU have arrived, a negative number when the length is impossible (0, 1 or over 254), and the total ADU length when the whole ADU is present.

## Hint 4: building the response header
`mbap_build` copies the request's transaction id and unit byte, not ones of its own. Protocol id is zero and the length field is the PDU length plus one. The response goes to the same connection that sent the request.

## Hint 5: when a reply ends
`rtu_rx_byte` remembers the last byte's time. A pause of 1.75 ms or more before the next byte means a new frame starts; `rtu_rx_done` is true only after 1.75 ms of silence since the last byte, and false for an empty receiver. A reply cut into parts with 500 us pauses is still one frame.

## Hint 6: one request on the bus at a time
Before sending a request, flush the RS-485 receive queue and wait for the bus to be silent (2.5 ms is the reference value; 2.0 ms is the rule). Send the whole frame back to back, then read the reply with `rs485_get` and feed every byte to `rtu_rx_byte` until `rtu_rx_done` or a 300 ms timeout.

## Hint 7: checking a reply before forwarding it
`rtu_check` must look at four things: length, CRC, the unit address and the function (or the function with bit 0x80 for an exception). A trimmed or wrong frame is never forwarded; the client gets exception 0x0B. A valid device exception is forwarded unchanged.

## Hint 8: two clients, one loop
The starter accepts one client with a blocking `zsock_accept` and handles one blocking `zsock_recv` as one request; it has no slot, buffer or poll loop. `gateway_run` must keep a connection, a receive buffer and a slot per client, poll the listener and both sockets together, and accept a second client while the first is open. A request split across recv calls waits in its client's buffer; it does not block the other client.

## Hint 9: exceptions, timeouts and the dead unit
A silent unit is not retried: wait for the reply timeout (300 ms), then answer the client that asked with function | 0x80 and code 0x0B. The 200 to 500 ms window is measured from the request frame on the bus; the usual mistake is to answer 0x0B with the wrong code (0x04) or to hold the other client behind that timeout, so the loop must keep serving the other socket while the bus transaction is in progress.

## Hint 10: what answer belongs to whom
In the twin window both clients use the same transaction id: route an answer by the connection and request it belongs to, never by transaction id alone. Do not cache a reply (values change every transaction) and do not send anything on the bus that no client asked for. `answer_exception` and `transact` are the functions the starter leaves for you; the mistake is to send 0x0B after a bus call without checking whether the device actually replied.

# Level 2

At least eight hints, from gentle to specific. The last ones name the function and the
mistake but give no code to paste.

## Hint 11: keep the level 1 loop working
Level 2 starts from the level 1 solution. Do not break the reply receiver, the bus silence or the exception codes while changing `gateway.c`; run both the sample quick check and a full run when you add each piece.

## Hint 12: a queue, not a direct call
The starter answers the first whole request it finds and blocks while the bus transaction runs. Level 2 needs each client's parsed requests kept in a bounded queue (4 or 16) and served one at a time in turn between the two clients. `q_push` adds, `q_next` takes the next client's request.

## Hint 13: busy is an answer too
When a client's queue is full, the request it just sent is not dropped and not sent on the bus: answer it at once with exception 0x06 (within 100 ms). A request answered 0x06 must never also appear on the bus later.

## Hint 14: round robin and order
Serving a client means taking one request from its queue, then moving to the other client, not emptying the first queue. Within one client the requests reach the bus in the order they arrived. `fifo_global` and `lifo_queue` are the usual mistakes: one shared queue lets a pipeline starve the other client, and a stack reverses the order.

## Hint 15: a stalled client is not a closed one
A partial ADU in one client's buffer is normal: keep polling both sockets and serve the other client while the first waits. Only a negative header (`mbap_parse` for length 0, 1 or over 254) or EOF closes a connection; a negative header closes only that connection, not both.

## Hint 16: closing cleanly
On EOF or error, close the socket, free its slot, clear its buffer and drop its queued requests. A slot that is only marked dead runs out of the eight network contexts before the eighth reconnect. A new connection must start with an empty buffer and must never receive the answer of the old one.

## Hint 17: late replies and flushing
A reply that arrives after its timeout stays in the RS-485 receive queue. Before every request, flush that queue so a late reply is not read as the next request's reply; the late repeat must get its own new value. Removing the flush in `transact` is the usual regression.

## Hint 18: unit 0 and the rest after a broadcast
Unit 0 is a broadcast: send its frame ONCE on the bus with `rtu_build`, expect no reply, send nothing to the client, and keep the next bus frame at least 100 ms later (the device turnaround, MB-SL says 100 to 200 ms). Waiting for a reply and answering 0x0B, or resting only 50 ms, are the common mistakes.

## Hint 19: reserved units and bad headers
Reserved unit ids 248 to 255 are answered `0x0A` at parse time and never reach the bus. An ADU with protocol id not 0 is skipped silently (not answered, not on the bus) and the next ADU in the same buffer is still processed. Do these checks before queueing; answering a reserved unit 0x0B or putting a wrong-length ADU on the bus is the usual mistake.

## Hint 20: the functions to change
The work is in `gateway.c`: `serve`, `parse_client` (if you split it out), `broadcast`, `service_sockets` and `gateway_run`. Replacing `transact`'s wait with a blocking second `recv` is the mistake that breaks `stalled-client`; keeping `serve` synchronous is what breaks `queue`. Read your poll timeout and your flush call first.

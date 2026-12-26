# Hint ladder: ColdGate, level 1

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

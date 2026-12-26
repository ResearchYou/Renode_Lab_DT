# Journal of Ioana Popescu

## Block 1, start (min 0)
Read the problem statement once from top to bottom. It is a lot: Modbus TCP on Ethernet, Modbus RTU on RS-485, two clients, one bus transaction at a time. I do not know CRC, so I will just copy the algorithm from the statement (start 0xFFFF, reflected polynomial 0xA001). Start with the pure functions because the statement hints that (section 6 glossary explains mbap_parse/mbap_build/crc).

Did TODOs 1, 2, 3, 4 in mbap.c and rtu.c: parse the 7-byte header, build response ADU, CRC-16, build RTU frame. Check the sample tests with `check`.
Result: mbap and crc/build pass. rtu-check-good and rx-paused fail because rtu_check and the receiver are still TODO placeholders. That is expected.
Feeling: confidence 3/5, frustration 2/5. Good start, but I typed too much this block (45 lines), it says the block costs 36 minutes. Need to slow down next block.
Next: implement rtu_rx struct, rtu_rx_byte, rtu_rx_done and rtu_check, then run check again.

## Block 2, start (min 36)
Did: filled rtu_rx.h with buf/len/last_us, wrote rtu_rx_byte (resets on >=1.75 ms gap, as in problem section 2 "Frame end"), rtu_rx_done, and rtu_check (CRC low first, unit, function or exception function with 2-byte PDU). Source: problem.md wire section and glossary for T3.5.
Expect: rtu-check-good and rx-paused pass, all sample tests green.
Result: 0 sample(s) failed, all green.
Feeling: confidence 4/5, frustration 1/5. Pure functions done, now comes the hard part: gateway.c with two clients and one bus transaction.
Next: transact() in gateway.c: wait for bus silence 2.5 ms, flush, send RTU frame, read reply with 300 ms timeout.

## Block 3, start (min 57)
Did: transact() in gateway.c. Wait until 2.5 ms since last bus byte (reference value in problem section 3), rs485_flush, rtu_build and rs485_send, then read bytes into struct rtu_rx with rs485_get, wait 300 ms max, use rtu_rx_done and rtu_check; copy PDU into reply. helper now_us() using k_cyc_to_us_floor64 from gw_bus.h comment.
Expect: compile later once gateway_run is written; the reply must be checked before forwarding.
Feeling: confidence 3/5, frustration 2/5. 300 ms timeout and 2.5 ms silence are from the statement.

## Block 4, start (min 86)
Did: added send_all helper, struct client with 520-byte buffer, and serve_one() that parses one complete ADU, calls transact, forwards the reply PDU with mbap_build or sends exception 0x0B, and consumes the bytes. Need string.h for memcpy/memmove.
Expect: next block rewrite gateway_run to poll two clients and accept both. I typed 48 lines again, close to the 50 limit.
Feeling: confidence 3/5, frustration 3/5. The protocol logic is okay but splitting it across blocks is slow.

## Block 5, start (min 124)
Did: replaced gateway_run with a zsock_poll loop over the server and two client slots. Each client has its own buffer; recv data and call serve_one (one request per client per loop); accept after serving so indexing of fds matches. Close client on recv <= 0 or serve_one error.
Expect: first twin run next block to see build errors or checks.
Feeling: confidence 3/5, frustration 3/5. Worried about ZSOCK_POLLIN macro names and compile errors since I haven't built the board code yet.

## Block 6, run 1 (~min 162)
Doing: first full `run-twin`, nothing changed since block 5. Expect: either a compile error (poll macros or missing declarations) or the simulation starting and maybe some checks failing.
Result: build failed: `array type has incomplete element type 'struct pollfd'`. So Zephyr's socket header does not define POSIX `struct pollfd`; it must use `struct zsock_pollfd`. Nothing else ran.
Feeling: confidence 3/5, frustration 3/5. Annoying compile error, easy fix.
Next: replace struct pollfd with struct zsock_pollfd and run again.

## Block 6, run 2 (~min 166)
Doing: changed `struct pollfd` to `struct zsock_pollfd` in gateway_run (source: compiler error from run 1).
Expect: build passes, host tests pass, simulation checks run.
Result: everything passed! 78/78 host cases, 12/12 checks, 31/31 points. The poll loop worked on the first board build after the zsock_pollfd fix.
Feeling: confidence 5/5, frustration 1/5. Relieved, I did not expect all simulation checks to pass on the first try. The problem statement was long and the rules R1-R14 are dense, but the reference values (300 ms timeout, 2.5 ms silence, 1.75 ms T3.5) made it clear what to write. I would have liked more time per block for typing, 25 lines is tight for gateway.c.
Next: none, session passed.

BLOCK DONE
# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first, then skimmed problem.md. This is a Modbus TCP-to-RTU gateway; I know Modbus from work (CAN/DBC is different but register maps are register maps). Zephyr/west/Renode are new to me. The pure functions (mbap, crc, rtu framing/check) are straightforward C. The gateway needs poll on two clients, a per-client RX buffer for split TCP segments, and one blocking bus transaction at a time with a 300 ms timeout and 2.5 ms silence before sending. Starter answer_exception is already fine for 0x0B; device exceptions can go through mbap_build unchanged. Writing the pure functions and the gateway in one go before the first run.
Result: typed mbap.c, rtu.c, rtu_rx.h and transact/helpers in gateway.c, started gateway_run, but typing-left said 207/140 lines so I reverted gateway_run to the starter for this block. Pure functions pass all 11 sample tests via check.
Feeling: confidence 4/5, frustration 2/5. The pure Modbus stuff was easy; the lab's typing budget counting every line caught me out, never had a tool that restricts how much code I type in 20 minutes. Weird, but fine.
Next block: rewrite gateway_run with poll on two clients, then run the twin.

## Block 2, before run 1 (~min 39)
Doing: put gateway_run back with zsock_poll over the server and two client slots, a 520-byte buffer per client, incomplete/partial ADUs kept until mbap_parse says whole, one transact per request, device exceptions forwarded via mbap_build, 0x0B via answer_exception. transact waits 2.5 ms quiet, flushes, sends, 300 ms timeout, checks reply with rtu_check.
Expect: build and native tests pass; twin should pass most R1-R14 checks, maybe timing/edge cases.
Result: about to run.
Feeling: confidence 3/5. The logic is clear, but Zephyr sockets/poll and the Renode timing are new to me.
Next: run-twin.
Result: PASS on first twin run: 78/78 host cases, 12/12 checks, 31/31 points. Two clients, split MBAP requests, bus timing, broken replies, dead units, own-answer all green.
Feeling: confidence 5/5, frustration 1/5. Clean first-shot pass. Modbus framing/CRC is the same everywhere and the poll loop was ordinary socket code; the annoying part was only the typing budget on block 1, not the tech.
Next: session passed, write feedback.

BLOCK DONE


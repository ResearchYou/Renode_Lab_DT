# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read the whole problem once (source: problem.md). It is a Modbus TCP to RTU gateway; I have heard of Modbus only in lecture, so I had to read the MBAP and RTU frame diagrams a couple of times. The CRC is new to me; I copied the polynomial/start values from the statement (source: problem.md section 2).
Doing: wrote mbap.c (mbap_parse and mbap_build), the rtu_rx struct in rtu_rx.h, and the CRC and rtu_build in rtu.c.
Result: no run yet because the host tests need rtu_rx and rtu_check too. I went over the typing allowance at first and had to revert rtu.c and redo it in smaller pieces. Of.
Feeling: confidence 2/5, frustration 3/5. The bit shifting for CRC makes me think hard.
Next: finish rtu_rx_byte, rtu_rx_done and rtu_check, then run check.
BLOCK DONE

## Block 2 (~min 35-75)
Doing: finished rtu_rx_byte, rtu_rx_done and rtu_check, then ran check. It compiled and all 11 sample tests passed. Then I copied the transact structure from the statement: wait 2.5 ms silence (source: problem.md section 3 reference values), flush, send, receive bytes with rtu_rx, check with rtu_check, 300 ms timeout.
Expect: transact should send one RTU frame and return the reply PDU or -1. Not tested on the twin yet because gateway_run still only accepts one client.
Result: check all PASS. typing-left says 50/50 so I stopped here.
Feeling: confidence 3/5, frustration 2/5. The pure functions were okay, the gateway loop is the scary part.
Next: rewrite gateway_run with zsock_poll and two client buffers.

## Block 3 (~min 75-107)
Doing: rewrote gateway_run with zsock_poll on server + two client fds, a 1024-byte buffer per client, mbap_parse loop for split requests, transact per complete request, forward reply with mbap_build or answer_exception 0x0B.
Expect: build passes; two clients connect; requests reach the bus.
Result: about to run the twin for the first time.
Feeling: confidence 3/5, frustration 2/5. The first version was too long and I had to make it compact to fit the typing allowance.
Result: run-twin passed everything! 78/78 host cases, 12/12 checks, score 31/31, lab passed on run 1. I was surprised the two-client poll loop worked on the first try.
Feeling after: confidence 5/5, frustration 1/5. The problem was long to read but the rules were clear once I looked at the frame diagrams.
BLOCK DONE


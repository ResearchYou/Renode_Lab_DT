# Journal — Sofia Martins

## Block 1, start (~min 0)
Read problem.md entirely. Wrote down abbreviations to look up: MBAP = Modbus Application Protocol header, ADU = Application Data Unit, RTU = Remote Terminal Unit, PDU = Protocol Data Unit, SCADA = Supervisory Control and Data Acquisition. Some are defined in the glossary, good. T1.5/T3.5 defined in glossary only.

Equations written down:
- CRC-16/MODBUS: start 0xFFFF, reflected polynomial 0xA001. Check value of "123456789" = 0x4B37, and of bytes 01 03 00 00 00 01 should be bytes 84 0a (low first).
- RTU frame: [unit][PDU][CRC low][CRC high]; length = n_pdu + 3.
- MBAP: tid(2) proto(2) length(2) unit(1) PDU. length = 1 + len(PDU). Whole ADU = 6 + length.
- Response timeout 300 ms; bus silence before request 2.5 ms; frame end 1750 us.

Things that confuse me in the wording:
1. mbap_parse negative when length is 0, 1 or above 254. What about length 254? "above 254" implies 254 is valid -> ADU 260 bytes, but a client buffer of 260 holds it. OK.
2. T1.5 is 860 us and T3.5 is 2.0 ms, but a reply frame ends after 1750 us of silence. Why 1750 and not 860 or 2000? I will follow the number explicitly given for the receiver (1750 us), as the text says "the one every receiver in this lab uses".
3. "Fill tid, proto and length when there are at least 6 bytes" — does it return negative even with only 6 bytes if length is bad? I think yes, the length is known at 6 bytes.

Plan this block: start with pure functions (the statement says the starter fails host tests until mbap.c and rtu.c work). Write mbap_parse/mbap_build first, then CRC. C pointers to struct h: careful, h->field is the same as (*h).field.

Doing: implementing mbap_parse, mbap_build and crc16_modbus.
Expect: cannot run the whole suite yet because rtu_build etc still stubs, but mbap and crc cases should pass.
Result: ran `check`. crc-123456789 PASS, all five mbap checks PASS. rtu-build, rtu-check-good, rx-paused FAIL as expected because those functions are still stubs. (rtu-check-bad-crc PASSes trivially because stub returns -1.)
Feeling: confidence 3/5, frustration 1/5. Good start, the math CRC worked first try. Slightly annoyed that `check` says 26 minutes for 39 typed lines — I need to watch my typing pace.
Next: implement rtu_build, rtu_rx struct + rtu_rx_byte/rtu_rx_done, rtu_check.

## Block 2, check (~min 50)
Doing: filled struct rtu_rx (buf[256], len, t_us); rtu_rx_byte resets when gap from last byte >= 1750 us; rtu_rx_done checks len>0 and now - t_us >= 1750; rtu_build appends CRC low first; rtu_check verifies CRC, unit, function or function|0x80 and returns n-3. (source: gateway.h / rtu.h comments and problem.md section 2)
Expect: all sample tests PASS now.
Result: 11/11 sample checks PASS, exit code 0.
Feeling: confidence 4/5, frustration 1/5. The math functions are straightforward for me. One doubt: rtu_check returns -1 for n<5; I checked 5 bytes is the minimum exception reply (unit + func + code + 2 CRC). For a 4-byte frame with only function (PDU length 1) it would also be refused — I think that is right because a valid reply has at least 2 PDU bytes, but I am not 100% sure the grader agrees.
Next: the gateway itself (transact, answer_exception, gateway_run with two clients). I need to think about zsock_poll and the timeouts before typing.

## Block 3 (~min 65)
Wrote out the transact algorithm before coding:
- wait 2.5 ms (5 ticks at 2000 Hz, each 500 us) so bus silent >= 2.0 ms,
- rs485_flush to drop stale bytes,
- rtu_build request, rs485_send,
- t0 = now; loop: if rtu_rx_done(now) break; if now-t0 >= 300000 us return -1 (timeout 300 ms); else rs485_get with 1-tick wait, feed rtu_rx_byte.
- after a frame: rtu_check(rx.buf, rx.len, unit, pdu[0]); if negative return -1; else copy rx.buf+1 for plen bytes into reply and return plen.
Note: TODO 10 says implement answer_exception, but the starter already writes the 9-byte exception ADU correctly (tid, proto 0, len 3, unit, function|0x80, code). I will keep it and only call it when transact fails; a device exception comes back as a positive PDU from transact and is forwarded with mbap_build unchanged.
Doing: implementing transact only this block.
Expect: compiles, sample tests still pass; gateway still starter loop so the twin would still fail, I will wait to run the twin until gateway_run is written.
Result: `check` exit 0, 11/11 sample tests still PASS, 29 typed lines.
Feeling: confidence 3/5, frustration 2/5. The transact loop seems reasonable, but I am not sure K_TICKS(1) waiting is the best way to detect 1.75 ms of silence; it polls every 500 us so it will notice between 1750 and 2250 us. That is under the 50 ms latency rule, so I hope it is acceptable.
Next: gateway_run with two clients, per-client buffers, zsock_poll and partial ADU handling.

## Block 4 (~min 90)
Doing: wrote struct client (fd, buf[520], len) and send_all() helper, then tried to write the whole gateway_run at once with zsock_poll: fds array server+2 clients, accept into free slot, recv into per-client buffer, loop mbap_parse / transact / mbap_build or answer_exception / memmove leftover bytes.
Result: typing-left said 96 typed lines, over the 60-line hard allowance! The harness refuses to run while over. I panicked a bit: the 20-minute block only fits about 30 lines and I tried to type the whole poll loop. I reverted gateway_run back to the starter so only struct client and send_all stay (17 typed lines), and I will write the poll loop more compactly next block.
Feeling: confidence 2/5, frustration 4/5. The logic is clear in my head but I type C slowly and too much at once. Note to self: check typing-left after each edit.
Next: replace gateway_run with the compact two-client poll loop, staying under 60 lines, then run the twin for the first time.

## Block 5, run 1 (~min 117)
Doing: replaced gateway_run with the compact zsock_poll loop (40 typed lines, 26.7 min): fds[0]=server, fds[1..]=connected clients; accept into a free slot and close a third connection; on revents recv into per-client buf[520]; loop mbap_parse (negative closes, 0 waits for more bytes, >0 whole ADU); call transact; mbap_build if reply PDU > 0 else answer_exception 0x0B; send with send_all; memmove leftover bytes.
Expect: the build succeeds and the host suite passes. I hope two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply and own-answer all work, though I am nervous about timing and about poll behaviour on Zephyr.
Result: ran the twin. Build PASS, host suite 78/78 PASS, simulation reached 32.5 s, and ALL 12 checks PASS: 31/31 points, task 10/10, verdict pass. Every check I was nervous about (bus-timing, no-answer, broken-reply, own-answer) passed on the first run.
Feeling: confidence 5/5, frustration 1/5. Huge relief. The slow C typing and the reverted block were worth it; the pure functions and the 300 ms timeout logic were right.
Next: lab passed. Ready to write feedback.json when the harness gives the schema.
BLOCK DONE
# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: skimmed problem.md; task is Modbus TCP <-> RTU gateway, 4 files with TODOs. Doing the pure functions first (source: hint topic list "start with the pure functions"): mbap parse/build, CRC + RTU build/check, rtu_rx struct. No Renode/Zephyr knowledge needed yet.
Expect: sample host check goes green.
Feeling: confidence 3/5, frustration 1/5. 2 a.m., wants green checks fast.
Next: run check.

## Block 1, check at ~min 21
Doing: banished the 0-placeholder functions in mbap.c and rtu.c; CRC copied the reflected 0xA001 loop from the spec (source: problem.md "The wire"), rtu_rx keeps buf/len/last_us.
Result: all 11 sample tests PASS (logs/check-01.log). Also wrote transact() in gateway.c with 2.5 ms silence, flush, send, 300 ms timeout, rtu_check on 1.75 ms done.
Feeling: confidence 3/5, frustration 1/5. Good, pure stuff done; gateway_run still starter one-client.
Next: rewrite gateway_run for two clients with zsock_poll next block.
BLOCK DONE

## Block 2, before run 1 (~min 31)
Doing: rewrote gateway_run: two client slots with own 520-byte buffers, zsock_poll over server + both sockets using struct zsock_pollfd / ZSOCK_POLLIN (source: problem.md section 1), parse ADU with mbap_parse, loop to process whole/keep partial for split TCP, call transact, build reply with mbap_build or answer_exception 0x0B.
Expect: compiles; two-clients, mbap, rtu-request hopefully green.
Feeling: confidence 3/5, frustration 2/5. Blind Zephyr compile, 2 a.m. brain, hopefully no type errors.
Next: run-twin.

## Block 2, after run 1 (~min 35)
Doing: ran the twin once.
Result: 31/31 points, 12/12 checks PASS, 78/78 host cases. Build, two-clients, split MBAP, bus timing, replies, no-answer (0x0B), broken-reply, own-answer all green on the first run.
Feeling: confidence 5/5, frustration 1/5. Done before the pizza gets cold. The poll loop + per-client buffers + one transact at a time was enough.
Next: nothing, take the points.
BLOCK DONE
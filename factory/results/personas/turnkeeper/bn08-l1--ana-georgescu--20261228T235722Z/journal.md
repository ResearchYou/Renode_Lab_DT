# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md fully once. This is MS/TP-like token bus: frame codec (CRC-8 0x81, CRC-16 0x8408) plus a node that answers polls/requests, postpones slow points and sends queued reports while holding token. TK_MAX_DATA is 16 for frames for us, long frames up to 501 must be counted through. R17 wants blocking waits, and slow tk_point_read sleeps 300.5 ms, so slow reads need worker thread(s) while the main loop keeps parsing bytes. Also wiring note: twin gives our UART bytes zero wire time and there is no RS-485 DE/turnaround timing; realistic code would still need those.

Plan: write tk_frame.c first, verify with check, then turnkeeper.c.

## Block 1, check (~min 20)
Doing: wrote tk_frame.c: reflected CRC-8/CRC-16, frame build (checks inverted, data CRC low first), parser with 60 ms silence reset, preamble resync on doubled 0x55, 16-byte data path, and skip counter for long frames. Also filled level-2 helpers tk_next_address/tk_slot_us.
Expect: all host cases pass.
Result: 18 of 18 passed on first check. No compiler warnings.
Feeling: confidence 5/5 on codec, frustration 1/5. The parser gap logic (check before processing new byte) is the subtle part, easy to get wrong by dropping the 0x55 after a long silence.
Next: write turnkeeper.c with blocking main loop, worker threads for slow point reads, deferred queue, outbox on token.
BLOCK DONE

## Block 2, before run 1 (~min 28)
Doing: wrote turnkeeper.c. Main loop blocks in tk_bus_get(K_FOREVER), parses frames, ignores dst != self (covers broadcast 255 and other stations). Token: sends at most one data frame (deferred slow answer first, else outbox) then token to tk_successor(). Poll -> type 2 reply. Request fast -> tk_point_read inline and type 6 reply; request slow -> immediate type 7 postponed and job to one of 3 worker threads, which sleep in tk_point_read, put the type 6 answer on deferred_q.
Expect: build okay; likely turn/reply/postponed/deferred/outbox pass. Risk: main thread inline fast read could delay a token; also send timing/tokens.
Feeling: confidence 4/5, pragmatic; this is standard token-bus state machine plus Zephyr worker threads.
Next: run-twin and read checks in order.

## Block 2, after run 1 (~min 30)
Doing: ran the untouched starter codec + new node on the twin.
Expect: core checks pass; watch for timing clashes between fast inline reads and tokens.
Result: 38/38 points, 16/16 checks PASS on first run. Idle 2% of never-idle instruction count. End reached at 8.01 s; 13600906 instructions.
Feeling: confidence 5/5, frustration 1/5. Clean first-run pass.
Mentor/realism notes: twin sends our UART bytes in ~5 us total with no wire time, no collisions, no 40-bit turnaround, and no DE timing; on real RS-485 I would add explicit driver-enable turnaround and byte-time-aware timing, and the 15 ms/250 ms margins here are generous. Slow sensor sleeping 300.5 ms is plausible but the fixed magic 0x80 threshold and idle model are lab-specific. Students will struggle most with parser resync/doubled 0x55, long-frame skipping, 60 ms gap boundary, and doing slow reads off the frame-receiving loop.
Next: session passed; write feedback when schema is provided.
BLOCK DONE


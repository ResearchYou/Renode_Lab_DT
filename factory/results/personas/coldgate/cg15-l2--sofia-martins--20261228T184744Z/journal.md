# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading: problem.md, renode/README.md, firmware/src/gateway.c, mbap.c, rtu.c, headers.
Notes to self:
- MBAP header = 7 bytes: tid (2), proto (2), length (2), unit (1). Length counts unit+PDU, so PDU length is length-1. Example: length 6 gives 5-byte PDU 03 00 00 00 01. Checks out.
- Level 1 already has transact (2.5 ms silence, flush, send, 300 ms timeout, CRC check) and mbap_parse/build.
- New work is TODO 12..16, all in gateway.c.
- Confusion: table says "a length of 0, 1 or above 254 closes that connection", and mbap.c already returns -1 for length < 2 or > 254 (so 0,1,255+). Good, consistent. Length 2 means unit + 1-byte PDU.
- "PDU 1 to 253 bytes": max length 254. Good.
- Queue size: reference says 4 or 16. I will use 4 (enough for pipe4, pipe8 overflow gets 0x06).
- Plan: bounded FIFO per client holding parsed requests; round-robin between clients; answer 0x06 immediately on full; reserved 248..255 answer 0x0A immediately (before queue/bus); unit 0 broadcast sends once, waits 100 ms rest, no reply; proto != 0 consume and skip; wrong length drop only that client; flush already in transact; on close clear buffer and queue.
- Should answer 0x06/0x0A use mbap_build with request header (tid + unit) and PDU [func|0x80, code]? Yes, "every answer to its own asker" and exception PDUs have function|0x80 then code. mbap_build sets proto 0 and length.
Feeling: calm, slightly overwhelmed by amount of new code; confidence 3/5.
Next: add queue struct and functions in gateway.c (TODO 12), keeping this block within 60 typed lines.

## Block 1, end (~min 20)
Did: added struct req (tid, unit, pdu, n), per-client FIFO queue of size 4 with q_clear/q_push/q_pop, and q_clear in drop() so a closed client's old requests are discarded.
Typed: about 42 lines (within allowance 60).
Expect: not runnable as level 2 yet, since parse loop still calls serve() directly and ignores queue. Next block: parse requests into queue, immediate 0x0A for reserved, 0x06 when full, skip proto != 0, broadcast handling, round robin.
Feeling: confidence 3/5, a bit tired already. Careful with the pointer/queue indexing.
BLOCK DONE

## Block 2, before run (~min 23+)
Doing: replaced serve() with parse_one() that parses complete ADUs into each client's queue; reserved 248-255 answered 0x0A immediately; queue full answered 0x06 immediately; proto != 0 skipped (consumed, no answer); wrong length closes only that client (drop clears buffer and queue). Dispatcher now pops one request round-robin (q_next, last client remembered) per loop and polls with timeout 0 when queues are non-empty. Broadcast unit 0 sends after 2.5 ms silence and sleeps 100 ms, no reply. Normal requests still use transact which flushes before sending.
Expect: builds; queue/broadcast/bad-requests hopefully closer; worried about timing of broadcast 100 ms rest and whether 0x06 within 100 ms holds since send happens during parse. Also worried that during a long transact the other socket isn't read, but that is at most one transaction (R19 allows it).
Typing this block: 55/60 lines (costs 36.7 min per typing-left — a lot, need shorter edits next block).
Feeling: confidence 2/5; implementation compiles in my head but pointer/memmove logic is new to me.
Next: run-twin.

## Block 2, after run 1 (~min 60)
Result: ALL 18/18 checks passed, score 40/40, task 3/3. Build and 78 host cases green.
Feeling: surprised and relieved, confidence 5/5. The careful reading paid off: queue size 4 matched pipe4 and pipe8 overflow -> 0x06; flush was already in transact; parse_one consuming wrong-proto ADUs handles proto_id followed by good request in same segment.
One thing I noticed while reading: problem.md uses many abbreviations (SCADA, MBAP, ADU, PDU, RTU, LIFO? no, FIFO) mostly explained in glossary, but "MB-AP/MB-SL/MB-TCP" only as reference names and "T1.5/T3.5" defined later. Still followed it because re-read each ambiguity.
BLOCK DONE


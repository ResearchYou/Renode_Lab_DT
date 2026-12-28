# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md twice, slowly. Things I had to look up or that are not defined here:
- "MS/TP" and "BACnet" — only says "in the style of MS/TP, BACnet's token-passing serial link"; I do not know this standard (source: problem.md intro). Statement says every number I need is here, so I use only the table.
- "CRC" — not defined in the text. I only have the rules: reflected polynomial, start value, sent inverted (source: problem.md "A frame"). I treat it as a bitwise shift/xor loop.
- "RS-485", "ISR", "TX/RX", "busy" — I know UART, but RS-485 and ISR are new words; the format description is enough.
- "BKPT"? no. "STAMP/LOAD" appear only in bus.log table.

Math I wrote down before coding:
- Header check is CRC-8 reflected: crc = 0xFF, for each byte: crc ^= byte; repeat 8 times: if bit0=1, crc = (crc >> 1) ^ 0x81, else crc >>= 1. "Over type to length" with the worked example `00 05 03 00 00` means 5 bytes: type, dst, src, len_hi, len_lo (source: problem.md table row 1). Function returns value BEFORE inversion; bus shows `fa` = ~0x05, so the function should return 0x05 for that example.
- Data check is CRC-16 reflected: crc = 0xFFFF, same loop with 0x8408; over data only, return before inversion. On the bus: invert, low byte first (`01 12 07` -> return 0xb171, bus `8e 4e`, because ~0xb171 = 0x4e8e, low byte 0x8e then 0x4e) (source: problem.md table row 2).
- Frame layout: 55 FF, type, dst, src, len_hi, len_lo, hcrc, then if len>0: data, dcrc_lo, dcrc_hi. No data check when len=0 (source: problem.md "A frame"). Token 3->5 is 8 bytes, request 8->3 point 0x12 tag 7 is 13 bytes.

Plan this block: implement tk_header_crc and tk_data_crc and tk_frame_build first, run `check` to see the CRC and build examples. The receiver state machine I will do after, because the 60 ms silence and the 300-byte skip need careful state counting and I do not want to rush it.

## Block 1, check 1 (~min 21)
Did: wrote tk_header_crc, tk_data_crc and tk_frame_build from the bit loop above.
Result: all 6 CRC cases and all 4 build cases PASS. All 8 tk_rx_byte cases fail because it is still the stub. 10 of 18.
Feeling: confidence 4/5, satisfaction 4/5 — the CRC bit loop worked on the first try and the worked examples match exactly. Calm.
Next: implement tk_rx_byte with a byte counter, the 55 FF preamble search (so a doubled 55 does not break it), the two checks, the 60 ms silence timeout (I pick 60000 us since 12 ms is kept and 130 ms are dropped), and a `skip` counter for frames longer than 16 bytes so bytes inside their data are never read as a new frame.

## Block 2, check 2 (~min 57)
Wrote tk_rx_byte: state is have (bytes stored, 0..8 then data), skip (bytes still to discard for a frame with len > 16), last_us. Before each byte, if a frame was in progress and t_us - last_us > 60000 us, I clear have and skip so the next frame starts fresh. Preamble search accepts 55 then stays at 1 if another 55 arrives, 55 FF moves to 2; then bytes fill buf[2..7], at 8 I check the inverted header CRC and read len = buf[5]<<8 | buf[6]. If len > 16 (TK_MAX_DATA) I set skip = len + 2 (data plus its two check bytes) and ignore everything until it runs out — this is how the 300-byte frame's inner token is not seen. If len == 0 I return the frame immediately at byte 8. Otherwise at have == 10 + len I compare received (buf[8+len] | buf[9+len]<<8) to ~tk_data_crc(buf+8, len).
Result: 18 of 18 PASS on the host suite, including noise/doubled 55, 12 ms kept, 130 ms dropped, wrong header/data checks, the 300-byte frame, and 16-byte data.
Feeling: confidence 5/5, satisfaction 5/5. It compiled and passed without a single correction, which is unusual for me with C.
Next: write turnkeeper.c node loop. Need to re-read R2–R8 and think about the token reply ordering and the sleep inside tk_bus_get for R17.

## Block 3, plan (~min 57)
Re-read requirements. My reading and notes:
- R3 says first byte within 15 ms of a token for me, then token goes to successor. R4 says at most one queued data frame per token. R7 says a queued report is sent once, with a token, within 6 of my tokens. So when type 0 (TK_TOKEN) arrives with dst == me: if tk_outbox_get gives a message, build one TK_DATA (type 6) to m.dst with m.data/m.len; then always build TK_TOKEN (type 0) to tk_successor(), no data. I send the report before the token, because the token is "passed on" after my turn.
- Poll (type 1) for me: reply type 2 (TK_POLL_REPLY) to f.src, no data, within 15 ms (R5). I saw `01 03 08 00 00` is poll dst=3 src=8, so reply dst=8 src=me.
- Request (type 5) for me: data is 01 point tag (3 bytes). Reply type 6 to f.src with data 81 point tag value_hi value_lo (5 bytes): value from tk_point_read(point) after the request; split int16_t into high and low unsigned bytes (v & 0xff, (uint16_t)v >> 8) within 250 ms (R6). Run says the six requests are fast points (<0x80), so the 300 ms sleep of slow points should not hit R6 here.
- Wrong check / frame for other station / broadcast request / bytes inside 300-byte frame: tk_rx_byte returns only good frames; I ignore f.dst != me so broadcast request (0xff) draws nothing (R8). I also require f.data[0] == 0x01 and f.len >= 3 before reading.
- Waiting (R17): `tk_bus_get(&b, K_MSEC(10))` blocks, so the processor sleeps and polls the queue only every 10 ms; token/poll/request bytes wake it immediately. 10 ms is under 15 ms so even a missed wakeup is still inside usage delay.
Ambiguity I note: "with a token" in R7 is not defined — I read it as during my token turn, since a token frame itself has length 0 and cannot carry data.

Writing turnkeeper.c now, then one `run-twin` to see the checks.

## Block 3, run 1 (~min 81)
Did: wrote send_frame (build into a 26-byte buffer with tk_address() as source, send only if build length > 0) and tk_run loop: tk_bus_get with K_MSEC(10), feed each byte to tk_rx_byte, ignore frames whose dst != self, then on TK_TOKEN send one outbox data frame if tk_outbox_get gives one and always send TK_TOKEN to tk_successor(); on TK_POLL send TK_POLL_REPLY to f.src; on TK_REQUEST check len >= 3 and data[0] == 0x01, call tk_point_read(point), split int16 value into high/low bytes and send 5-byte TK_OP_REPLY (0x81, point, tag, hi, lo) to f.src.
Result: first twin run passed ALL 14 checks, 32/32 points, verdict pass. idle 2% of a never-idle processor; token use/reply/outbox measures all within limits; host functions 18/18; trusted files unchanged.
Feeling: confidence 5/5, relief 5/5, a little surprised 4/5 — the whole thing worked on the first run. The formatting and exact state order mattered more than the maths here.
Next: session passed, so write feedback.

BLOCK DONE


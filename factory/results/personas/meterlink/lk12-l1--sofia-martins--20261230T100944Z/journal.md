# Journal of Sofia Martins

## Block 1, start (min 0)
Reading problem.md carefully. New words for me: flag, byte stuffing, check (CRC), control byte, send/receive number, modulo 8, information frame, ready / not ready, acknowledge, association, window, outstanding, cumulative, noise, reassemble, void. Some are defined in the Terms table, some I only understand from the examples.

Notes/equations before coding:
- CRC-16/X-25: reflected poly 0x8408, start 0xFFFF, final XOR 0xFFFF; check on "123456789" must be 0x906E. I will write the bit-by-bit shift register: c ^= byte; 8 times: if c&1 then c=(c>>1)^0x8408 else c>>=1; return c^0xFFFF.
- Frame between flags: addr, ctrl, info (0..64), check_low, check_high. Stuffing 7E->7D 5E and 7D->7D 5D applies between flags. Frame body length between flags 4..68 bytes; shorter/longer/wrong check/ending in 7D ignored.
- E2 check: info frame addr 21 ctrl 00 info 01 02 10 7E gives 7e 21 00 01 02 10 7d 5e af d0 7e. I can use this to verify my ml_build.
- E3 connect 0x93 info 04 30 -> accepted ctrl 0x73 same info. E4 answer ctrl 0x20 = R=1,S=0.

I will start with firmware/src/ml_frame.c only (pure functions ml_fcs, ml_build, ml_rx_byte). I must keep the typed lines under the block allowance, so I use compact code.
Expect: host tests build/fcs/build/rx green (maybe ml_may_send/ml_acked only level 2).

## Block 1, check (~min 30)
Did: wrote ml_fcs, ml_build (with 7E/7D stuffing over addr..check), ml_rx_byte state machine (flag closes and reopens; 4..68 body; check; escape before flag ignored; address not compared here). Also wrote small ml_may_send and ml_acked formulas even though level 1 may not test them.
Result: check says 3 cases passed, 0 failed. Good, examples E1/E2 match.
Feeling: confidence 4/5, frustration 1/5. The state machine I had to think twice about "one flag ends and starts the next frame": I keep open=true after a flag so the closing flag can open the next frame; repeated flags just reset n.
Next: write ml_run in firmware/src/meterlink.c (connect/disconnect accepted, refused without connection, reassemble split request, ready acks, one-frame answers, R/S numbers). Watch the 30/60 typed-lines limit.

## Block 2, before first run (~min 64)
Did: wrote ml_run. State up/vs/vr. Connect ctrl 93 -> accepted 73 with its 2 info bytes, reset vs=vr=0. Disconnect 53 -> accepted 73, up=false. Not up and any other valid frame -> refused 1F. Up: information frame bit0=0, s=(ctrl>>1)&7; if s==vr take it (vr=(vr+1)&7), append info to msg; when op=01 len=02 and 4 bytes present, read register with ml_reg_read, build answer 81 reg reg len len value and send info ctrl (vr<<5)|(vs<<1), vs++. I send ready (R=vr RR) for every request frame before the answer (allowed free choice; satisfies R5 literally). Duplicate s==(vr-1)&7 gets ready again. Other control frames (reader RR/RNR) ignored while connected.
Expect: build, host-tests, framing, connect, reads, split, sequence, ignores maybe green. Concern: whether extra ready before a whole-frame answer upsets sequence or split timing; also whether reader expects an answer to duplicate.
Run it now.

## Block 2, run 1 result (~min 68)
Result: every check passed, 22/22, LAB_RESULT passed=1 verdict=pass. Build, host-tests 324/324, R1-R7 all green. I did not need a hint or a second run.
Feeling: confidence 5/5, relief 5/5. Surprised it worked first time; the examples E1-E5 and the control-bit table made the bit positions clear once I wrote them out.
Comments for the lab: the Terms table is helpful, but some abbreviations (FCS/CRC, HDLC, RR/RNR, N(S)/N(R)) are introduced very fast; I looked up HDLC mentally and deduced FCS means the check from context. The phrase "One flag may end a frame and start the next; flags in a row are nothing" needed careful reading; the cut-frame example RX_PREFIX in the tests clarified it. "free design choice: an explicit ready before an answer or only its number" was important because otherwise R5 ("a frame that is part of a request is acknowledged with ready") could be read as requiring ready only for partial frames.

BLOCK DONE


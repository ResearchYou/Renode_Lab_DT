# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md closely. It says "in the style of MS/TP, BACnet's token-passing serial link" and lists abbreviations that are NOT defined: MS/TP, BACnet, RS-485, CRC (only polynomial/start given), "reflected", "header check", "token", "poll", "master", "successor". I will note these as unclear wording, but the lab gives all numbers I need.

Frame format (from problem.md "A frame"):
bytes 0-1: 55 FF
byte 2: type, 3: dst, 4: src, 5-6: length (high, low), 7: header check
then len data bytes, then 2 data-check bytes (low, high).

Equations I write before coding:
- Header CRC-8: start c=0xFF; for each of the 5 bytes type..length: c ^= byte; repeat 8 times: if c&1 then c=(c>>1)^0x81 else c=c>>1. Function returns c BEFORE inversion; on the bus it is sent as ~c. Check: type..length = 00 05 03 00 00 should return 0x05 so bus shows 0xFA.
- Data CRC-16: same idea start c=0xFFFF, reflected poly 0x8408, 16 iterations per byte; return c before inversion; on bus send ~c low byte first. For 01 12 07 should return 0xB171, bus bytes 8E 4E.
- Frame build: for a token 3->5: 55 ff 00 05 03 00 00 fa.

Plan block 1: write tk_header_crc, tk_data_crc, tk_frame_build and check them with `check` (the codec test). rx_byte state machine next block because of my typing pace.

## Block 1, check 1 (~min 15)
Doing: typed header CRC, data CRC, frame_build.
Result: header_crc and frame_build token/poll pass. data_crc FAIL: got bb84 wanted b171. I had written "repeat 8 times" but coded 16 iterations per byte. Fixed b<16 to b<8.
Check 2: all 3 header_crc, all 3 data_crc, all 4 frame_build PASS. 10 of 18 pass. The 8 rx_byte cases fail because that function is still the stub that returns 0.
Feeling: confidence 4/5, frustration 1/5. The CRC equation matched once I did 8 shifts, not 16 (a 16-bit register has 8 shifts per byte, of course).
Next: implement tk_rx_byte state machine: wait for 55, then FF; if length 0 frame ends at 8 bytes; if length > 16 skip len+2 bytes; silence > 60 ms drops partial frame. Also note 0x55 0x55 FF must keep the second 0x55.

## Block 2, check 3 (~min 27)
Doing: wrote tk_rx_byte as byte-state machine: find 55, then FF (keep 55 55 -> wait for FF), 8-byte header, check header CRC, len=0 returns immediately (token/poll have no data check), len>16 counts len+2 bytes then drops, len<=16 waits 8+len+2 bytes and checks data CRC, partial frame dropped if gap >60 ms. First version was 72 typed lines (over 60 allowance); I compacted formatting to 41 typed lines.
Result: 18 of 18 host tests PASS.
Feeling: confidence 4/5, relief 5/5. The 300-byte frame inside test was the one I worried about; skip counter handled it.
Next block: turnkeeper.c node. Plan from problem.md:
- main loop: tk_bus_get with blocking wait (K_MSEC(1/2)) so CPU sleeps (R17).
- on token type 0 dst=me: if a deferred slow answer is ready or outbox has a report, send exactly ONE type 6 frame, then send token type 0 to tk_successor(); src=me. (R3, R4, R7, R15)
- on poll type 1 dst=me: type 2 no data to poller, src=me. (R5)
- on request type 5 dst=me, len 3 data 01 point tag:
  - fast point (<0x80): tk_point_read now, answer type 6 81 point tag val_hi val_lo (R6)
  - slow point (>=0x80): send type 7 postponed no data now, hand read job to worker thread so main not blocked 300 ms; when worker has value mark slot ready; main sends it while holding token (R14, R15).
- ignore broadcast request (dst 255), other stations' frames, bad CRC already dropped in codec (R8).
Need two slow requests at once, so two worker threads or shared job queue.

## Block 3 (~min 50-90)
Doing: wrote node infrastructure in turnkeeper.c: 8 slow-answer slots, a shared job message queue, two worker threads that block on k_msgq_get then call tk_point_read (sleeps 300 ms for slow points) and mark slot ready under irq_lock; send_frame helper using tk_frame_build; on_request: fast requests answered immediately type 6 with 81 point tag hi lo; slow requests get type 7 postponed, slot allocated, job queued. tk_run still placeholder sleep (to write next block).
Typing accounting: first draft 34 lines, added on_request and hit 61 lines, merged one declaration to reach exactly 60 allowance (block costs 40 min).
Feeling: confidence 3/5. Tricky bits I am unsure about: (1) calling tk_point_read(fast) in main thread - statement says "each call makes its caller sleep", maybe it blocks too long and misses a token deadline 15 ms? (2) broadcast request dst 255: I ignore because R8 says broadcast request draws nothing. Will test with twin next block.

## Block 4, before run 1 (~min 118)
Doing: added on_token (send one ready slow reply, else one outbox report, then token to successor) and tk_run main loop: blocking tk_bus_get(K_FOREVER), parse frame, ignore if dst != me, handle token/poll/request. Broadcast dst 255 is ignored by f.dst != me.
Expect: builds; idle passes because main blocks and workers block; maybe some timing checks fail (fast read in main? slow postponed? outbox?).
About to run run-twin for the first time.

## Block 4, after run 1 (~min 121)
Result: ALL 16 checks PASS on first twin run, 38/38 points, 14/14 task checks. Idle 2% of never-idle (limit 50%). Seed 1879741849. Every check listed green: frame-check, ignores, turn, token, poll-answer, reply, postponed, deferred, outbox, one-frame, frame-gap.
Feeling: confidence 5/5, surprise 4/5. I expected timing mistakes. I think separate sleep workers for the 300 ms slow reads were the key, and waiting in K_FOREVER blocking call gave idle.
Note for feedback: many undefined abbreviations in problem.md (MS/TP, BACnet, RS-485, CRC, reflected polynomial, "token", "poll", "master"); I only understood "reflected" by matching the worked examples. Also "if the length is not 0" was important: length-0 frames have no data check, which took careful reading.
Next: session goal passed. Waiting for feedback form.

BLOCK DONE
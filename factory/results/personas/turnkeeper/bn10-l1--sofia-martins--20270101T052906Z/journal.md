# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md carefully. Terms I had to look up / notes:
- MS/TP, BACnet: not defined in the statement, only "token-passing serial link". I know CAN exists, not this. OK, rules are self-contained.
- CRC: not defined. Statement gives polynomial and start; I infer standard LFSR bit-by-bit CRC (reflected = shift right, XOR poly when LSB is 1).
- "Header check: CRC-8, reflected polynomial 0x81, start 0xFF, over type to length, sent inverted."
  Equation I will use for each byte b: crc ^= b; for 8 bits: if crc&1: crc=(crc>>1)^0x81 else crc>>=1. Return crc before inversion; bus byte = ~crc.
- "Data check: CRC-16, reflected 0x8408, start 0xFFFF, over data, sent inverted, low byte first."
  Same loop with 16-bit crc and poly 0x8408. Bus bytes: ~crc low, then ~crc high.
- Frame: 55 FF type dst src len_hi len_lo hcheck [data dcheck_lo dcheck_hi].
- Ambiguity: statement mentions "master that is alone (level 2)" and header has L2 functions tk_next_address / tk_slot_us, but the title says level 1. host test example expects tk_next_address(4,3)=5, (15,3)=0, (2,3)=4 and tk_slot_us(a)=500000+10000*a. I will implement these too so level 2 tests would pass (guessing wraparound 0..15 skipping self).
- Ambiguity: "sent inverted" could mean bitwise complement or byte order; worked examples (crc 0x05 -> fa, data 0xb171 -> 8e 4e) confirm bitwise ~ and low byte first for CRC-16.
...

Checking tk_rx_byte requirements: returns true only for a whole good frame. Long frames (>16 data) must be counted through, not emitted (test expects only the poll after a 300-byte frame). Gap timeout must be between 20 and 90 ms; I choose 60 ms.

Tried to write the whole codec at once and the typing meter said 103 lines, over the 60-line block allowance. Reverted tk_rx_byte and the two level-2 functions to stubs to stay inside the block. (I would have preferred a warning before writing, but deleting is free; note for feedback.)
Ran `check`: all 3 tk_header_crc cases PASS, all 3 tk_data_crc PASS, all 4 tk_frame_build PASS; the 8 tk_rx_byte cases fail because it is still a stub. 10 of 18.
Feeling: confidence 4/5 on CRC math (the worked examples match what I derived), slight frustration at the typing allowance catching me mid-file.
Next block: implement tk_rx_byte (60 ms timeout) and the level-2 helpers, then tk_run.

## Block 2 (~min 22-59)
Doing: implemented tk_rx_byte: 60 ms silence reset, 55 FF sync (retry on doubled 55), header CRC check, absorb len>16 frames via skip=len+2, store data/CRC for len<=16, verify data CRC.
Expect: all host suite cases pass.
Result: check shows 18 of 18 passed. Good.
Typing meter: 56 lines this block (37.3 min), slightly over the 30-line pace but under the 60 hard limit. Note for feedback: the 20-minute block accounting makes writing a 60-line file cost nearly 40 minutes, which I did not expect from "about 30 lines per block".
Feeling: confidence 5/5 on codec; time pressure mild (59 min used of 180).
Next: write tk_run: receive loop with tk_bus_get, answer poll/request, postpone slow points with worker thread, send one deferred/outbox frame per token then token to successor. Also add level-2 helpers if space allows.

## Block 3 (~min 59-96)
Before coding, equations/logic:
- Reply data for request (01 point tag): 81 point tag value_hi value_lo (big-endian value, by analogy with length high/low in header; "value_hi value_lo" is stated explicitly).
- Slow point >=0x80: send type 7 no data at once, hand {requester, point, tag} to one worker thread via k_msgq; worker sleeps ~300.5 ms in tk_point_read, stores ready answer in defers[] under irq_lock.
- On token for me: pick at most one ready deferred, else pop outbox report; send it, then token to tk_successor() (first byte within 15 ms, so send immediately). If neither, just token.
- Poll for me: type 2 reply to poll, no data, to poller. Ignore dst 255 (broadcast), other stations.
Doing: wrote turnkeeper.c with worker thread and receive loop. 56 typed lines (37.3 min).
Expect: build OK; some checks may still fail, first run is a baseline.
Feeling: nervous about bit/thread details I have not used before (Zephyr threads, message queue).
Run: about to call run-twin.
Result: run-twin passed everything on the first try! Build, 18/18 host cases, idle 1% (limit half of 790000000), frame-check, ignores, turn, token, poll-answer, reply, postponed, deferred, outbox, one-frame, frame-gap: 16/16 checks, 38/38 points. LAB_RESULT verdict=pass.
Feeling: surprised and relieved, confidence 5/5. The hardest part for me was the C plumbing (threads, message queue) and the undefined jargon, not the CRC math. The worked examples in problem.md and host tests made the CRC conventions checkable, which helped a lot.
Done: task passed, session can end here.
BLOCK DONE


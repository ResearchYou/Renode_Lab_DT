# Journal of Sofia Martins

## Block 1, start (min 0)
Reading problem.md and the headers. Terms I had to look up in the glossary: BMU, CMU, PDU, daisy chain, hop, auto-addressing, contactor, precharge, inrush, CRC, record, SNAPSHOT, READ_ALL, LIMITS, STATUS, SoC, OCV, coulomb counting, RC pair, tick, derating, charge taper, latch. Some abbreviations in the fault list are still not written out: F1..F9 are only names, and "delta-t riders" in a comment in proto.c is unexplained English slang to me (I note it but it seems to be just a comment).

Frame layout I wrote down:
- frame = 0xA5 | len | cmd | addr | payload(len-2 bytes) | CRC_hi | CRC_lo
- len counts cmd + addr + payload, min 2, payload max 64.
- CRC-16/CCITT-FALSE over bytes from len through payload (not sync, not CRC), poly 0x1021, init 0xFFFF, no reflection, no xor; sent high byte first.
- total frame bytes = len + 4 (because sync+len before and 2 CRC after; header overhead 6 = 2 fixed + 2 cmd/addr + 2 CRC).

I will start with TODO 1 in chain.c: the CRC and the frame build/parse. I am not sure about the boundary between CHAIN_ERR_SHORT and CHAIN_ERR_LEN when the declared length is impossible but the buffer is also short; the header says check in order SYNC, SHORT, LEN, CRC. I read the tests: len < full header is SHORT; once at least 6 bytes are present, an impossible declared len is LEN; truncation of an otherwise valid declared length is SHORT; trailing extra byte should give CRC. I implement that order carefully.

## Block 1, check 1 (~min 27)
Did: implemented crc16_ccitt (bitwise long division, init 0xFFFF), frame_build (A5, len=n+2, cmd, addr, payload, CRC high byte first), frame_parse (order SYNC, SHORT, LEN, then CRC; trailing byte yields CRC error).
Expect: all CRC/frame checks pass, the rest still fail because they are stubs.
Result: PASS for crc_check_value, crc_empty_and_null, crc_single_zero_byte, crc_four_bytes, frame_build_layout and all frame_parse checks. 42 passed, 106 failed overall. The remaining failures are frame_build_error, chain_rec_decode, chain master and proto TODOs.
Feeling: confidence 3/5, frustration 2/5. The CRC bit loop worked on the first try; reading the tests before coding saved me on the SHORT vs LEN order, though I am still not fully sure what the CMU does with a trailing byte.
Next: frame_build_error, chain_rec_decode, then chain_transact and chain_auto_address.

## Block 2, check 2 (~min 55)
Did: frame_build_error uses 0xC0|cmd with one error byte; chain_rec_decode big-endian fields (15 vs 19 bytes); chain_transact builds and sends per attempt, calls chain_wait_answer with 0 retries and loops attempts<=retries, returns CHAIN_ERR_SHORT on timeout; chain_auto_address sends next=1 with CHAIN_ADDR_RETRIES and returns payload[0] unless error/timeout.
Expect: all TODO 1 and 2 checks pass.
Result: all 29 chain checks PASS, 56 passed / 78 failed overall; failures only in proto.c TODOs 5-8 now.
Feeling: confidence 4/5, frustration 1/5. The timeout formula in the tests matched base+hop*addr and the fake clock confirmed the retry count.
Next: read test_proto.c and implement the SoC and limits functions, writing the equations down first.

## Block 3, check 3 (~min 80)
Equations before coding:
- Coulomb counting: 1 virtual second = 60 pack seconds. dSoC = -(I[A] * dt_virtual_s * 60) / (3600 * CAP_A). With current in 0.1 A and dt in ms this is current_da * dt_ms / 12,000,000, subtracted because positive current is discharge.
- Rest: |current_da| <= 5 for 2000 ms, then each cell SoC = mean_i soc_from_ocv_mv(mv[i]).
- Limits: vmax sets charge table, vmin and hottest module set discharge table; if any module invalid or age > 500 ms output 0/0 and do not change the latch; charge latch min() while charging, 0 ends the charge, re-arm only when table is back at 12 A.
Did: implemented soc_update and limits_update.
Expect: all SoC, charge/discharge limit and charge latch checks pass.
Result: all those checks PASS; 79 passed, 32 failed; failures only in protect_update and balance_update.
Feeling: confidence 4/5, frustration 1/5. The units were clear once I wrote the 60 s per virtual s factor explicitly.
Next: protect_update (timing and one-shot open), then balance_update.

## Block 4, check 4 (~min 120)
Did: protect_update checks OV at >=4200 mV, UV at <=2850 mV, OT at >=600 (0.1 degC), COMMS when link_ok=false; flags in p->flags; state priority OV, UV, OT, COMMS; open_request only for cell/thermal fault, mains closed, |I|<=50 A, one-shot via p->opened. balance_update re-evaluates every 1000 ms, allowed only at rest or charge taper, keeps an already-bleeding cell above min+5 mV, adds at most 2 cells strictly above min+15 mV picking the highest.
Expect: all host checks pass.
Result: check 4: 95 passed, 0 failed. I also then started bms.c TODOs 3-8: startup auto-address and PING, precharge state machine with 400 ms timeout and retry after 200 ms, SNAPSHOT/READ_ALL with one retry, ping localize, control step with SoC/limits/protection/balance/STATUS/LIMITS, opening only after 120 ms within 50 A, balancing send on mask change.
Feeling: confidence 3/5, frustration 2/5. Pure logic is verified; bms.c is untested and I am unsure about the 120 ms opening wait inside the 100 ms slot and about F5 timing.
Next: run the twin to see the build and report.

## Block 5, run 1 (pre-run)
Expect: firmware builds at least; maybe some checks pass (CRC, auto-address, limits rate) while F4/F5/F7/F9 timing may still be off.
Feeling: nervous 2/5 about the first real run.

## Block 5, run 1 (~min 240)
Did: typed all the bms.c changes (auto-address, precharge, SNAPSHOT/READ_ALL, ping localize, control, balance send, slot/service).
Expect: build succeeds; host tests still pass.
Result: run-twin refused before building: it says the 588 changed lines this block took about 392 minutes and uses up the 240 minutes left, so there is no time left for a run. I did finish the host check earlier (95 passed, 0 failed), but I never got to see the twin report.
Feeling: confidence 2/5 on the firmware logic, frustration 5/5. I did not realise changing the whole bms.c in one go would be charged as one huge block; I should have paced the edits and run the twin earlier.
Next: none, the session time is exhausted.

BLOCK DONE
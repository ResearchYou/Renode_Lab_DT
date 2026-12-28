# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md and the given firmware. Words I had to look up in the statement: RS-485, CRC, CCITT, ppm, Zephyr, Renode, RTOS. Only the CRC is explained in enough detail to implement (start 0xFFFF, poly 0x1021, no reflection, no final XOR; check 123456789 -> 0x29B1). "R11" and "R12" are skipped in the rule table; I assumed no rules are missing. Also "period 50..200 ms" in R14 could mean full period or half period; 50 ms lit + 50 ms dark fits both, so I will use the existing FLASH_HALF_MS=50.

Equations written down before coding:
- frame total length = 3 header bytes + len payload bytes + 2 CRC bytes = len + 5.
- CRC over bytes 0 .. len-3, compared with (buf[len-2]<<8)|buf[len-1].
- MAIN green alignment: corridor_phase(t_corr, offset_ms[node], cycle_ms) == 0, with t_corr = last_sync_value + (local_now - local_at_sync). Next boundary in (cycle - phase) % cycle ms.

Doing: implemented crc16_ccitt_false and frame_parse in frame.c with header-length check and big-endian CRC check.
Expect: host test line 26 (0x29B1) turns green.
Result: `check` says "tests: 9 cases, 0 failed", exit code 0. So the CRC and the length/CRC parser build and pass the sample tests. Typing says 27 typed lines, this block costs 20 minutes.
Feeling: confidence 4/5, frustration 2/5. Relieved the CRC bit loop worked on the first try; still worried about the control loop and the clock alignment.
Next: read control.c / seq.c / plan.c carefully again and design the SYNC, holdover and fault state machine.
BLOCK DONE

## Block 2, design and bus input (~min 20-51)
Wrote the state machine on paper first. Let t_corr be the corridor time and t_loc our loop's synthetic millisecond counter. On a valid SYNC at local now with payload C and last byte timestamp t_b: sync_corr = C + (now - t_b), sync_local = now, and later t_corr = sync_corr + (now - sync_local) (uint32 wrap is fine). Next MAIN-grid boundary is at rem = (cycle - corridor_phase(t_corr, offset_ms[node], cycle)) % cycle.
For R9 cycle slew: at the end of AR_CROSS I will choose the next cycle length from the grid target, but clamp the change from the previous cycle length to +/-6 ms. AR_CROSS may be longer than 100 ms while waiting for the grid (statement allows this), and must stay >= 90 ms.
R8: a frame is ignored unless frame_parse==0 and its address is 0x0F or 0x10+node. For reassembly I keep a byte buffer; if the length byte says more than 16 I drop one byte and slide to resynchronise; a whole wrong-length/CRC frame is consumed by the length field. Since the statement says frames arrive together, I use the timestamp of the last byte for the SYNC.
R14: on a fault edge level=1 I latch fault_latched; it only clears on a valid RESET frame (type 0x05, len 1) for our address; then restart at PH_FLASH_START.
Doing: added frame reassembly, SYNC decode/update and RESET handling to control.c (no fault/alignment transitions yet).
Expect: it still needs the fault and alignment code before it will behave differently; I did not run the twin yet because the new variables have no transitions using them.
Feeling: confidence 3/5, frustration 3/5. The byte reassembly is the part I am least sure about because pointers/indices are not my strong side in C; I checked the shift loop by hand twice. Also 47 typed lines this block, which `typing-left` says costs 31.3 minutes instead of 20, so I will try to type less next block.
Next: add fault latching/flashing, startup WAIT_ALIGN and the AR_CROSS grid transition, then compile.
BLOCK DONE

## Block 3, finish and first twin run (~min 51-84)
Doing: added the fault latch and PH_FAIL_FLASH entry/exit on RESET, WAIT_ALIGN waiting for corridor_phase == 0, the AR_CROSS grid transition clamped to +/-6 ms from the previous cycle length, and made the 50 ms flash apply to PH_FAIL_FLASH too. Typing-left said 49 lines this block, 32.7 minutes. Then ran the twin (run 1, seed 91918177).
Expect: build and host tests pass; I was not sure whether the first run would pass startup/conflict because I had only checked the state transitions by hand.
Result: run-01 passed everything: 34/34 points, 17/17 checks, 80/80 host cases. The report numbers I noted: MAIN green off the grid by 2.00 ms (limit 5), cycle off by 2.00 ms (limit 20), cycle-length change 4.00 ms (limit 6), green wave band 0.999 of MAIN green (limit 0.75), silence off offset 2.00 ms (limit 5), fail-safe flashing 1.0 ms after fault (limit 200). It built, ran 65 s to the end, and used 118.8 s of the 200 s processor budget.
Feeling: confidence 5/5, frustration 1/5. Very relieved; the one thing I was unsure about (whether my byte-buffer shift and uint32 corridor-time subtraction were right) did not cause a failure. The report says "all four controllers", so my delay of SYNC timestamp and the +/-6 ms clamp seem to work on the grader's other files.
Next: the session says the session ends when the character passes, so wait for the feedback schema. No more code changes needed.
BLOCK DONE


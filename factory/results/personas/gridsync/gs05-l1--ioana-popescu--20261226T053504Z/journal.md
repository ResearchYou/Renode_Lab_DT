# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom once, then section 3 carefully. Started with ptp_parse and ptp_build_delay_req as section 7 says. Big-endian is reversed from x86, need to shift bytes in. Types and lengths from table: 0x0/0x8 44, 0x1/0x9 54, 0xB 64. correctionField is signed 1/65536 ns, so divide by 65536. Time is 6 bytes seconds + 4 bytes nanoseconds. Not sure how strict the grader is on signed correction rounding, going with truncation like the sample (2.5 -> 2).

## Block 1, run 1 (~min 37)
Doing: wrote ptp_parse (checks version 2, length == received length == table length, big-endian fields, correction /65536, time 6+4 bytes, Delay_Resp requester at 44, Announce fields at 47+) and ptp_build_delay_req (54 bytes, type 1, domain 0, own at 20, seq at 30, master at 44).
Expect: build passes, maybe some native cases pass; exchange tests fail because exchange.c is still TODO.
Result: build PASS; native 37/56, failing cases are all exchange_rx returned 0. Wrote 46 typed lines, the run charged the block 36.8 min (slower than my 25-line pace — noted, try shorter edits).
Feeling: confidence 3/5, slightly stressed it already cost 37 min for one block.
Next: exchange.c next block.

## Block 2, start (~min 37)
Doing: section 4 again and section 2. Writing exchange state: remember own/master, last Sync (seq, t2, correction) until its Follow_Up arrives; remember our sent Delay_Req (seq, t3) until matching Delay_Resp with requester==own. Offset = (ms - sm)/2 from the two-way equations (ms = delay+offset, sm = delay-offset). Only count domain 0, source == master, matching seq, Sync not used up, request not answered. Keeping it short so I don't blow the 50-line allowance again.
Expect: native tests exchange cases pass; simulation then runs but servo/quality still UNSYNC/zero.

## Block 2, run 2 (~min 71)
Result: build PASS, native 45/56. All remaining failures are servo tests: servo-first-offset (first offset must be removed by a step), servo-ahead-step/direction/learns/remembers (a clock ahead must run slower, and after 40 offsets of one sign the rate must not go back to zero). So exchange/parse look right.
Typing 43 lines, block cost 34.4 min. Session now around min 71 of 100, only 2 runs used. Feeling: 3/5, relieved exchange works but worried about the time left for servo + quality + foreign messages.
Next: servo (step first offset, PI controller), then quality (locked only after confidence).

## Block 3, start (~min 71)
Doing: servo first call: step by -offset. Later: rate = -(4*offset + integral), integral += offset/2 each sample (8 samples/s). Clock ahead (positive offset) -> negative rate. Integral learns the crystal error so a steady offset does not drop rate back to zero. Clamp rate to +-200000 ppb. Quality: need 8 consecutive offsets within 600 ns before LOCKED; drop back to UNSYNC if |offset| > 800 ns.
Expect: servo host tests pass; quality maybe test expectations differ; simulation likely still fails accuracy/foreign checks until quality and filtering tuned.

## Block 3, run 3 (~min 96)
Result: everything passed! Build PASS, native 56/56, simulation all 11 checks PASS, 22/22 points. LOCKED at 3.81 s, largest locked error 0.197 us, thermal 0.098 us, foreign 0.062 us, rate error 0.53 ppm, 6-8 requests/s. Typed 31 lines, block cost 24.8 min.
Feeling: confidence 5/5, really glad the PI with integer integral worked first try. The main stress was the typing pace charging extra minutes for long edits.
Next: done, write feedback.
BLOCK DONE


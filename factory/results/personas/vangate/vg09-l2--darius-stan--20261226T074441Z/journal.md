# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md for examples. It's an online-judge style thing: 0x300 cluster and 0x210 doors already look filled in, TODOs left are level 2 in gw_uds.c / gw_isotp.c / main.c. Found the VIN and drop-counters reads in gw_uds.c (source: problem.md "Level 2"). Wrote 62 F1 90 + "WGATEVAN000000001" and 62 D0 01 + 12 big-endian uint32 counters.
Feeling: confidence 3/5, tired but it's mostly copying bytes. Next: the multi-frame ISO-TP sending in gw_isotp.c.

## Block 2, start (~min 23)
Did: first frame 1L LL + 6 bytes, consecutive frames 2N with 7 bytes, wrap counter mod 16, wait after block size, STmin conversion (ms and 0xF1..F9), all in gw_isotp.c (source: problem.md "Level 2", hint topics). Left flow-control parsing for next block to stay under typing limit.
Feeling: confidence 2/5, C makes me count lines like Codeforces time limit. Next: vg_isotp_tx_fc and diag_thread.

## Block 3, start (~min 54)
Did: flow-control parsing (CTS/WAIT/OVFLW, BS + STmin) and the loop in diag_thread that sends FF, waits on diag_fc_q, sends CFs with STmin sleep (source: problem.md "Level 2", hint topic 16).
Feeling: confidence 2/5. Pretty sure something will off-by-one in the block size or wait. Next: run-twin and read the verdict like a submission.

## Block 4, start (~min 74)
Block 3 got rejected for typing 49 lines over the 40 limit, firmware rolled back, so I rewrote the same flow-control code in gw_isotp.c and the diag_thread loop more compactly.
Before run: expect native-tests green and the long diagnostics answers to look right. Feeling: 2/5, annoyed at the typing limit. Next: run-twin.
Result: first run 229/230 host cases; isotp-blocks-14 failed because after the last consecutive frame I still said "waiting for flow control". Fixed: only wait for FC if not done.
Second run: all 230 host cases and all 14 checks PASS, 23/23 points. Cool, the sim actually ran the whole 30 s shift and the multi-frame VIN/drop-counter reads worked.
Feeling: confidence 5/5, tired but happy. Next: done.
BLOCK DONE


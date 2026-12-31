# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read level2/problem.md and level1/problem.md once, skimmed quakenet2.h, test_level2.c and the starter. The level-1 core is already implemented in this tree; level 2 adds the streaming beacon parser, a stricter detector confirmation, peak, Pd/AMP and resync under junk.
Plan:
- copy quakenet2.h, test_level2.c, Makefile into firmware; run check to see the baseline;
- implement qn_rx_feed as a sliding-window frame finder (max frame 24, beacon is fixed 14 bytes, src 0, CRC checked), so a cut frame or bogus length cannot hide a following beacon;
- set detector confirmation to 140 consecutive samples at/above 4.0 (bench reference rule), keep pick_n = pending_n - 25;
- keep the last 512 band-passed samples in qn_detector for qn_pick_peak;
- implement qn_pd with two 2nd-order high-passes at ~0.9-1.0 Hz and two plain integrations, history ring for qn_pd_um;
- wire AMP into process_sample/serve_slot (sent once, after PICK, before/next to HEARTBEAT).
Realism notes so far: relative to a real Zephyr/nRF52 product, the QnAccel register model and the single-byte ISR timestamping of radio bytes are simplified, but the clock/ISR discipline is believable. Students will stumble on the payload 0x7E inside the beacon test and on the 140-sample confirmation vs the old 51.

## Block 1 end (~min 33, over typing pace)
Did: wrote quakenet2.h (with my fields), patched quakenet.c parser/peak/Pd and changed detector confirmation to 140.
Hit a tooling friction: copying the 251-line test_level2.c counted as typed lines and blew the block allowance; I reverted test_level2.c/Makefile to stay legal and will add the test file in pieces next blocks. Old level-1 check compiles cleanly; the 3 failures are exactly the old 51-sample confirmation / short-burst tests, expected under the new 140-sample rule.
Feeling: typing budget 3/5 annoyance, confidence 3/5. Next: add test_level2.c in two pieces, then run check and tune the Pd corner/noise.
BLOCK DONE

## Block 3 (~min 66-96)
Finished test_level2.c; check passes 135/135 (parser, 140-sample confirmation, peak, Pd with two 0.85 Hz high-passes). Wired parser, peak, Pd/AMP and qn_pd_init into main.c. Next: network run to verify build, sync, PICK/AMP timing.
Result: run-twin passed 28/28. Detector bench 8 traces/6 picks pass. All PICKs within 100 ms, peak exact, AMP Pd within 1.5 (S4 closest 135 vs 104 um). S1 resync sent 3 times, stopped on ACK behind junk.
Realism notes for mentors: the simplified QnAccel register model and the hub not pacing bytes (air time only charged) are the unrealistic parts; the beacon-in-junk resync and Pd filter design are the main teaching points. Students will likely use 51 confirmation from level 1 or a single high-pass and fail bursts/noise.
Feeling: confidence 5/5, satisfaction 4/5. Next: if asked, run audit with QN_AUDIT=1.
BLOCK DONE

## Block 2 (~min 34-69)
Did: put back the level-2 test file and Makefile; split the 251-line test file across blocks to stay under the 160-line allowance (first 125 lines written, remainder next block).
Feeling: typing budget 4/5 irritation, confidence 3/5. Next: finish test_level2.c, then wire main.c and run check.
BLOCK DONE
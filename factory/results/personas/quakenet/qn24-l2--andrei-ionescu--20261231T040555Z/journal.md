# Journal of Andrei Ionescu

## Block 1 (~min 0-40)
Read the starter first (main.c, quakenet.c, quakenet.h), then skimmed problem.md. Level 2 is basically the level 1 station plus a junk-safe beacon parser, leaky/HP double integration for Pd, peak in PICK and AMP frame.
Wrote quakenet.c: sliding 14-byte window + CRC/type/src check for qn_rx_feed, 140-sample confirmation in qn_detector_step, z history ring for qn_pick_peak, two 0.9 Hz high-passes + two plain integrations for qn_pd_step/qn_pd_um (source: problem.md "Peak and displacement"). Also wired rx_byte, peak/PD state and AMP transmit in main.c (source: problem.md "Peak and displacement" and "AMP" table).
Copied quakenet2.h/tests/Makefile then hit the typing allowance: 405 lines typed, way over 140. Deleted the test copy and trimmed quakenet2.h to empty to fit the block; will rewrite the header and split the test copy across the next blocks. The current tree does not compile yet (empty quakenet2.h).
Feeling: confidence 3/5, frustration 3/5. Annoying that the toolchain counts copied test files against my typing pace; in industry you'd just `cp` the test.
Next: rewrite quakenet2.h, bring in test_level2.c in pieces, run check.

## Block 2 (~min 40-78)
Did: rewrote quakenet2.h compactly. Tried including ../../problem/level2/test_level2.c from the test file (source: problem.md "What is given"), but check runs in a sandbox that only sees firmware/, so the relative include failed. Wrote a compact smoke suite instead, fixed a bad CRC assertion of my own (my test expected an intact beacon after flipping a payload bit; flipped CRC means no report), then all 63 checks passed: parser behind junk/cut/wrong-CRC, 40 bursts, 4 arrivals, long 1.86 s hold, peak, all 5 Pd cases.
Feeling: confidence 4/5, annoyance 2/5. The native suite is green, the displacement with two 0.9 Hz high-passes and two integrations is inside 1.5x on every case including noise.
Next: run the twin and read the "run-twin" report.

## Block 3, run 1 (~min 78)
Did: ran the twin with the level 2 implementation as is. Host suite 95/95, detector bench 8 traces / 6 picks, all network checks green (heartbeats, sync, TDMA, picks, retransmit, beacon resync behind junk, peak, Pd/AMP). station-audit is audit-run only.
Result: LAB_RESULT passed=1 score=28/28.
Feeling: confidence 5/5, satisfaction 4/5. First try on the twin and it is green across the board. The 4.5 minutes waiting for Renode on a 45 s run is painful compared to a 2 s Keil download, and burning 38 minutes of "typing" to copy a 250-line test file is absurd, but the result is there.
Next: nothing to fix unless audit is run; ready to finish.

BLOCK DONE


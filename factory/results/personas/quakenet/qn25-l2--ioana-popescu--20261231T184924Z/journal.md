# Journal of Ioana Popescu

## Block 1 (~min 0)
I read problem.md and level1/problem.md, then quakenet.h, quakenet2.h and the tests. The level 1 code is already filled in, so the new pieces are the parser, the longer detector confirmation, peak/Pd and AMP.
I wrote qn_rx_init and qn_rx_feed. I keep the last 24 bytes with their timestamps and on every byte check whether a whole valid beacon ends here. That way a 0x7E inside the payload does not break it, and junk/cut frames before a beacon are ignored.
Feeling: confidence 2/5, a bit anxious because there are many new functions. Next: change rx_byte in main.c to use the new parser, then run check.
## Block 2 (~min 31)
Doing: changed rx_byte to call qn_rx_feed and on_beacon to take struct qn_beacon. Also changed the detector confirmation to 140 consecutive samples (139 after the first crossing), which is what the bench reference uses and still fits inside the 1.86 s promise.
Ran check: only undefined references remain (qn_pick_peak, qn_pd_init/step/um), so the parser and detector changes compile.
Feeling: confidence 2/5, glad the build side is clean. Next: write qn_pick_peak and the Pd filter, then hook them into main.
## Block 3 (~min 51)
Doing: added a 512-sample ring of |band-passed z| to qn_detector and wrote qn_pick_peak, taking the max over the 100 samples from pick_n and converting mg to 0.1 mg.
Feeling: confidence 3/5, peak felt straightforward after reading the test. Next: the Pd filter with two 1 Hz high-passes and two integrations.
## Block 4 (~min 71)
Doing: added qn_pd fields, two 1.0 Hz high-pass biquads followed by two plain integrations (mg -> um), and the 3 s peak lookup qn_pd_um.
Ran check: 135 checks, 0 failed, ALL PASS! That includes parser, bursts, long hold, peak and displacement.
Feeling: confidence 4/5, relieved the host suite is green. Next: wire peak into the PICK, feed qn_pd_step, and add AMP to process_sample/serve_slot, then a network run.
## Block 5 (~min 94)
Doing: wired qn_pd_step into process_sample, put qn_pick_peak in the PICK's second field, and after 300 samples built the AMP payload with pick time and qn_pd_um. Added AMP send in serve_slot after PICK and before HEARTBEAT.
Expect: build and native-tests pass; network checks for parser/AMP/Pd hopefully pass, detector bench should match the 140-sample rule.
Feeling: confidence 3/5, first real run. Next: run-twin.
Result: PASS, 28 of 28 points! Host suite 95/95, detector bench 8 traces 6 picks, all sync/TDMA/PICK/peak/Pd checks green. Pd values close (153/129, 132/146, 100/92, 580/605, 262/242 um).
Feeling: confidence 5/5, very relieved and a little surprised it worked on the first network run. Next: session is passed, write feedback.
BLOCK DONE


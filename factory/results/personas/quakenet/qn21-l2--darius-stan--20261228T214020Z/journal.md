# Journal of Darius Stan

## Block 1, check 1 (~min 29)
Doing: copied quakenet2.h and Makefile, added the include to quakenet.c and main.c. First read was too much text, mostly looked at the test examples.
Expect: compile errors for the missing functions.
Result: link fails, no main -- my test_level2.c copy is only a placeholder, so the sample tests did not come through. Annoying.
Feeling: confidence 2/5, frustration 2/5. C is not Python, the setup already ate my patience.
Next: put the real test file in and add the parser functions.
BLOCK DONE

## Block 2, check 2 (~min 66)
Doing: wrote qn_rx_init and qn_rx_feed as a sliding 24-byte window, scanning for any 0x7E start that ends on the current byte with good CRC, type beacon, src 0. Thought about the 0x7E inside the payload from the test example (source: test_level2.c whole_beacon uses 0x7E bytes).
Expect: parser cases pass, still link error until the other functions exist.
Result: still no main in my placeholder test file, so I only confirmed it compiles.
Feeling: confidence 3/5, frustration 3/5. The parser logic is like a sliding-window problem in Python, that part I get.
Next: stop fighting the sample test file, write the remaining functions and try the twin.
BLOCK DONE

## Block 3, check 3 (~min 106)
Doing: changed the confirmation from 50 to 140 samples (from the problem text about replay.py), added a 512-sample |z| history for qn_pick_peak, and wrote qn_pd with a 0.85 Hz high-pass then integrate twice with 0.01 s steps. Gravity removed by the high-pass.
Expect: maybe Pd close to the examples, detector rejects 0.5 s bursts and still picks arrivals.
Result: still cannot run because my test_level2.c has no main. Ugh.
Feeling: confidence 2/5, frustration 3/5. The 0.85 corner is a guess from the 0.7-1.0 Hz range; no way to verify yet.
Next: make a tiny main to actually run tests, then wire main.c and AMP.
BLOCK DONE

## Block 4, check 4-5 (~min 130)
Doing: replaced the placeholder test with a small main copied from the sample cases: 4 Pd cases, 40 bursts, 4 arrivals. Fixed two compiler errors on one line (braces and fabs on an int).
Expect: see if Pd and detector numbers are near the wanted ones.
Result: fails 0. Pd got 152/150, 315/300, 285/200, 493/500. The 285 vs 200 is kind of close to the 1.5x edge but passes. Detector passes the bursts and arrivals.
Feeling: confidence 3/5, relief 4/5, still suspicious of the filter guess.
Next: wire rx_byte to qn_rx_feed, send peak and AMP in main.c.
BLOCK DONE

## Block 5, run 1-3 (~min 160)
Doing: wired qn_rx_feed into rx_byte, added peak to PICK, qn_pd_step in process_sample, AMP queued 300 samples after pick and sent once in serve_slot. First twin run failed host pd-2 by a hair (276 vs limit ~274). Raised the Pd high-pass from 0.85 to 0.98, then to two cascaded 0.95 Hz high-passes before the two integrations (source: hint from twin "which part of the noise survives two integrations?").
Expect: noise after two integrations down, P wave still gets through.
Result: run 2 all passed except AMP S3 Pd 355 vs 235 (limit 353). Run 3 ALL PASS, 28/28, verdict pass. Pd pairs like 86/91, 75/67, 368/389, 127/109, 154/135. Took the amp within 5s too.
Feeling: confidence 5/5, relief 5/5. Tired but the twin finally said pass. Cool sim, just way too much text.
BLOCK DONE


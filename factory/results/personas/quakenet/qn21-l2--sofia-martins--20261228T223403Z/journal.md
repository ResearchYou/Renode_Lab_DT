# Journal of Sofia Martins

## Block 1 (~min 0-39)
Read problem.md and level1/problem.md. Terms I had to guess/note: "n7", "ACK bitmap", "TDMA", "superframe", "LTA", "Pd", "AMP" — level1 glossary explains most; level2 uses "pick_n", "QN_PEAK_SAMPLES" in the header. Copied quakenet2.h and Makefile (kept a short test stub in test_level2.c for now so I can fit the typing budget; will fill the tests next block). Wrote qn_rx_init and qn_rx_feed: keep a sliding window of the last 14 bytes with each byte's timestamp, accept only len=10/type=BEACON/src=0/valid CRC, report the first byte's time. This should resync behind any junk without a parser state to lose (source: problem.md "Every intact beacon ... whatever came before it"). Also added the include of quakenet2.h in quakenet.c.
Feeling: confidence 3/5 — the 14-byte window relies on a beacon always being 14 bytes. I checked the frame formula: len=10 => len+4=14.
Next: finish test_level2.c compactly, change rx_byte in main.c, set detector confirmation to 140 samples, then check.
BLOCK DONE

## Block 3 (~min 79-99)
Doing: wired everything into main.c. rx_byte now calls qn_rx_feed and rebuilds the payload for on_beacon; PICK second field gets qn_pick_peak; qn_pd_step runs on every raw sample; when sample index reaches pick_n + 299 I build the AMP payload (pick time u32, Pd u16) and serve_slot sends it once after any PICK and alongside a HEARTBEAT if due. Initialised rx_parser and pd in main().
Expect: build and native tests pass; network run maybe picks/pd issues.
Result: run 1 passed every check, 28/28. Detector bench passes (95/95 host cases), all picks within 100 ms, peak exact, Pd within factor 1.5 on all five working stations (S1 77/93, S2 52/47, S3 215/162, S4 115/107, S5 135/124 um), beacon-resync worked behind junk, AMP sent once at ~3.2 s. Station-audit not judged in the everyday run.
Feeling: confidence 5/5, relieved. The wording was dense ("ACL bitmap", "pick_n", "confirmation of 140 samples") but the equations and the level-1 glossary made it fit.
Next: write feedback.
BLOCK DONE

## Block 2 (~min 39-79)
Wrote a compact firmware/tests/test_level2.c (same checks as the given one, comments removed to fit the typing budget). Added the detector sample history z_hist[] to struct qn_detector, changed the confirmation rule to 140 samples at or above 4.0 (source: problem.md detector-bench "confirmation of 140 samples and 4.0"), implemented qn_pick_peak (max |z| over 100 samples from pick_n, in 0.1 mg) and qn_pd_init/step/um.
For Pd I wrote the equations first: 1 mg = 9806.65 um/s^2; three cascaded 2nd-order high-passes at 0.75 Hz (corner between 0.7 and 1.0 Hz as required) to remove the 1 g and the low-frequency noise that two integrations would blow up, then trapezoidal integration twice with dt = 0.01 s. I keep the last 512 displacement values and take the peak over the 300 samples from pick_n.
Ran `check`: exit code 0 (compiled with -Wall -Wextra -Werror; all local checks silent = passed).
Feeling: confidence 3/5 — surprised the three-stage high-pass passed the 100 um noisy cases; I still need to see it on the network run.
Next: wire the parser, peak and AMP into main.c, then run the twin.
BLOCK DONE


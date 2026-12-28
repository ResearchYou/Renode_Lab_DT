# Journal of Cristian Neagu

## Block 1 (~min 0-37)
Read level2 problem and level1 statement once. Copied level2 header/tests mentally and started implementing: wrote the new beacon parser (ring of last 24 bytes, resync on any 0x7E), changed detector confirmation to 140 samples, added peak ring buffer and Pd double-integration with 0.8 Hz high-pass, and edited quakenet.c. Ran into the typing allowance: had to park the test files and main.c changes to stay under 100 lines this block, so only quakenet.c changes remain. Feeling: impatience 4/5, confidence 3/5. Next block: restore header, Makefile, tests, then main.c integration and check.
BLOCK DONE

## Block 2 (~min 37)
Doing: restored compact quakenet2.h/Makefile and a quick local test; parser, bursts, arrivals, peak and Pd all passed my check (only my own parser time expectation was wrong). Wired qn_rx/qn_pd/peak/AMP into main.c.
Expect: builds and runs; some check still red maybe.
Feeling: speed 4/5, confidence 3/5.
Next: run the twin and look at first red check.
Result: first network run is green across the board: 28/28, all 14 task checks pass, detector bench 8 traces/6 picks. Audit not judged locally but station uses the same detector.
Feeling: relief 5/5, tired 4/5. Time to grab pizza.
BLOCK DONE


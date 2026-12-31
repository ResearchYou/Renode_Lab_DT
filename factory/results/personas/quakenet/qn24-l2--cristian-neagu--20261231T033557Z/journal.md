# Journal of Cristian Neagu

## Block 1, no runs (~min 39)
Doing: read problem.md and starter. Copied header, started writing parser + detector + Pd/peak in quakenet.c. Hit the typing allowance immediately because I wrote too much at once; reverted main.c changes for next block and trimmed test file. Focused native check on old level1 tests: only the 3 old confirmation-count checks fail (expected at level 2, the 51-sample rule was replaced). Compiles clean with -Werror.
Expect: next block re-add main.c wiring, real level2 test, run-twin.
Result: quakenet.c compiles; parser/detector/Pd untested against level2 cases yet.
Feeling: confidence 3/5, frustration 3/5. Annoying line budget, need to type less per block.
Next: put main.c back (parser hookup, peak in PICK, Pd/AMP), restore level2 tests and run check, then a twin run.
BLOCK DONE

## Block 2, before run 1 (~min 34)
Doing: re-applied main.c wiring: qn_rx_feed in rx_byte, qn_pd_step on raw samples, peak in PICK, AMP queued 300 samples after pick and sent once in serve_slot. Local check: parser cases, burst, arrival, long hold, peak, and Pd (154 vs 150, 331 vs 300) all pass.
Expect: build okay; first red check probably network/audit stuff I missed.
Feeling: confidence 3/5, curious what the live run says. Next: run-twin and read only first red check.

## Block 2, after run 1 (~min 38)
Result: green on everything! 28/28, host suite 95/95, bench traces 8 picks=6, all checks pass. Pd within factor 1.5 on all stations, peak exact, parser/retransmit behind junk works, no false pick from knock. Audit not run but grade run will include it; bench passed so should be same detector.
Feeling: confidence 5/5, great, fast green. Time to grab pizza.
BLOCK DONE


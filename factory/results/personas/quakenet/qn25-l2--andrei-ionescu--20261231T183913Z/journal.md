# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter: main.c already has the level 1 radio, sensor ring and slot scheduler, quakenet.c has the level 1 logic filled in. Skimmed the level 2 statement after the code, like I do. Obvious work: a sliding 14-byte window for beacon recognition, change the 140-sample confirmation, peak from the existing LTA ring, two high-passes at 0.9 Hz around the double integrator, AMP queued after 300 samples and sent once in serve_slot.

Did all of it in one go: parser in quakenet.c, qn_pick_peak using lta_energy, qn_pd_init/step/um with 2 high-passes at 0.9 Hz and dt=0.01, wired the new parser and AMP/PICK peak into main.c (source: problem.md sections 1 and 3 for the rules and the allowed displacement filter designs).

## Block 1, after first check (~min 20)
Result: `check` compiles clean with -Wall -Wextra -Werror and all 135 native checks pass, including the parser-behind-junk cases, bursts, long hold, peak and all Pd cases. Good sign, but the host tests are not the Renode run.
Feeling: confidence 4/5, frustration 2/5 (typing quota jumped to 138 lines because I rewrote the parser straight into the file; budget says this block costs 39.4 minutes, annoying).
Next: run the twin once with the emulated network, see if the radio/receiver side and AMP timing behave. Want to see what the check report says about beacon-resync and pd-accuracy.

BLOCK DONE

## Block 2, run 1 (~min 39)
Doing: first twin run of the level 2 firmware (parser, 140-sample confirmation, PICK peak, 0.9 Hz double-HP Pd, AMP once after 3 s).
Expect: build passes; host-level logic should give picks on the 1.86 s holds and no picks on the 0.5 s knock; check the network checks (beacon-resync, pd-accuracy, peak-accuracy) and see what fails in Renode.
Result: first twin run passed everything: 28/28 points, 15/16 checks (station-audit is audit-only), verdict pass. Picks within 100 ms on all working stations, peak exact on all five, Pd inside factor 1.5 on all five, beacon behind junk understood at once, S1 sent 4 times and acknowledged at the last. The 2 high-passes at 0.9 Hz were enough for the noise; the 0.9 corner gave Pd slightly high on S1 (320 vs 372 um) and S2 (130 vs 109 um) but within 1.5.
Feeling: confidence 5/5, very happy with a clean first network run. Still annoyed that the first block was billed 39 minutes just for typing 138 lines, but it paid off.

BLOCK DONE


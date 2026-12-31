# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the starter and the level 2 page. Missing functions are parser, detector confirmation, peak, Pd, AMP. Tests look like a checklist, so I'll fill them in and hit the native tests, then fix whatever is red. No runs yet, will use `check` first (free).

## Block 1, check 1-2 (~min 40)
Doing: wrote parser, detector 140-sample confirm, peak, Pd (two 0.8 Hz HP + integrate), AMP. `check` passed everything after fixing the velocity filter mixing its state with the integrator (classic copy-paste bug, 7400 um offset).
Result: ALL PASS 135 checks. Typing was 99 lines this block so the harness charged it as 40 min; ouch, need to type less per block.
Expect: network run should mostly work; watch S1 beacon resync and Pd accuracy.
Next: run-twin.
Feeling: confidence 4/5, frustration 2/5 at the typing meter.

## Block 1, run 1 (~min 44)
Doing: ran the twin after all host tests went green.
Result: everything passed first try, 28/28. Beacon behind junk OK, peaks exact, Pd all within limits (S1 168 vs 144 etc).
Feeling: confidence 5/5, tired but happy; the only annoying part was the typing meter charging 40 minutes for one edit session.
Next: done, take the points.
BLOCK DONE
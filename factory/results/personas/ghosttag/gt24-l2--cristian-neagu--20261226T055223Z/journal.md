# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Skimmed the problem and starter. SipHash, ratchet, packet build and verify are already there, so only TODO 5 (boot/journal scan+recovery) and TODO 6 (next payload lease renewal) are empty. Wrote both: scan both pages slot by slot, decode committed records, pick highest generation, mark uncertain if invalid non-erased slot after newest before first erased (or slot 0 of other page if newest is last slot), skip 32 epochs when uncertain, then reserve a lease (erase other page on rollover, write body 36 bytes then commit 4 bytes separately). next_payload reserves when epoch==lease_end, emits, then advances epoch and key.
Expect: maybe small mistakes in journal edge cases, but should compile and get most tests.
Note: run-twin refused at first because I typed 162 lines over the 100-line allowance; compressed the code to 76 typed lines (same logic) and now running.

Result: everything green on the first run! Host suite 0 failures, all 6 areas pass, endurance 2000 epochs passes, Renode fleet passes 11/11 points, energy 75/80, recovered=1, replays/clone rejected, FLEET SURVIVED.
Feeling: confidence 5/5, frustration 2/5 only because of the typing-limit refusal before the run and the 30-minute charge for compressed lines; otherwise fast green loop.
Next: done, writing feedback.

BLOCK DONE


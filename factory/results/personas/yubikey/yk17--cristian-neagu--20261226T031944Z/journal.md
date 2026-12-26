# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Skipped rereading the whole thing, just looked at the helpers. Wrote persist_state to find the first blank slot, erase if full, write the record. restore_state scans valid slots for the highest counter, loads it, erases and writes it to slot 0; if none, erases and zeroes state. Expect the 9 missing checks to go green.
Feeling: confidence 3/5, tired but it looks like the reference shape. Let's see.
Result: run 1 all 32 checks green, 9/9 task checks, 1 erase per power-up. Took ~20 min including the run wait. Nice, done in one shot.
Feeling: confidence 5/5, pleased. The report was clear enough that I didn't need hints.
Next: write feedback.

BLOCK DONE


# Darius Stan — journal

## Block 1, start (~min 0)
Skimmed problem.md. It's about a token that must survive power cuts. I mostly looked at the examples and the check list. 13/16 checks pass already? Easy points maybe. C code is long, barely understand it. I'll just hit Run first like Codeforces submit to see verdict.

## Block 1, run 1 (~min 5)
Result: 13/16, same as starter. Failing CUT_TWICE (counter 16), CUT_IN_ERASE (counter 48), ALWAYS_A_COPY ("sector 1 was erased while it held the only record with counter 10").
Feeling: confidence 2/5, frustration 2/5. Okay so only 3 red, but C is weird.

## Block 1, after hints 4 and 5 (~min 12)
Took hint 4: when one sector is full, erase the OTHER one and write new record there, keep old until new complete.
Took hint 5: restore scans all RECORD_SLOTS, remembers sector of newest by highest counter; persist continues in that sector.
Doing: removed the erase-at-boot from restore_state, scan all 106 slots and remember current_sector. persist_state writes to first blank slot in current_sector; if full, erase the other sector and write there.
Expect: all 16 green, or at least the 3 red ones.
Feeling: confidence 3/5. The source: hints 4 and 5 plus problem.md table about sectors.

## Block 1, run 2 (~min 20)
Result: 16/16 green! "ALL TOKEN SECURITY CHECKS PASSED". CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY all fixed. The sector ping-pong and no erase at boot worked first try.
Feeling: confidence 5/5, pretty happy. Honestly was mostly copy-from-hints but it compiled and passed. Cool sim.

Next: done, submit.
BLOCK DONE
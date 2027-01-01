# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first (ghost_protocol.c, main.c, header) then skimmed problem.md.
Level 2, TODOs 5 and 6: boot scan/recover/lease and next_payload. The record helpers and crypto are already there, good.
Plan: write both functions in one go, two-page scan stopping at first erased slot, highest generation, uncertain slot = invalid after newest up to first erased (or slot 0 of other page when newest is slot 101), skip 32 epochs, then reserve lease with 36-byte body + 4-byte commit.
Expect: check passes the sample journal areas.
Result: check passed on the first try, 109/109 across all areas including rollover, torn body, corrupted record, 2000-epoch endurance. Every journal checkpoint green. Wrote a bit over pace (137 lines, so this block costs ~39 min) but fine.
Next: run the full twin to confirm the swarm and the graded recovery/energy checks. Feeling: confidence 5/5, not even surprised, the pseudocode was explicit.

## Block 1, run 1 (~min 40)
Doing: ran the full twin on the implementation above.
Expect: all eleven checks pass, energy 75/80 on tag 1, grade 11/11.
Result: passed 11/11, GHOST_VALIDATION passed=1 energy=75/80, endurance suite 139/139, rank recovery boot 2 at epoch 1728 with one erase. Done on the first run.
Feeling: confidence 5/5, satisfied. The lab was basically a spec-reading exercise; the journal pseudocode was precise enough to implement blind.

BLOCK DONE


# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read main.c and ghost_protocol.c first, skimmed problem.md afterwards. Zephyr/Renode is new to me but the actual work is pure C in ghost_protocol.c: two flash pages, 40-byte records, CRC/commit, lease of 16 epochs. Level 2 gives SipHash, ratchet, packet build and record encode/decode; I only need TODO 5 (boot: scan both pages, newest generation, detect uncertain invalid slot after newest, skip 32 epochs if uncertain, reserve lease at next slot/rollover) and TODO 6 (next_payload: emit in lease or renew at lease_end then emit, advance once).
Wrote both in one go. Plan: run check, expect maybe edge cases in rollover/torn handling.
Feeling: confidence 4/5, frustration 1/5. Straightforward state machine once the journal rules are read carefully.

## Block 1, check 1 (~min 15)
Doing: compiled with check. First failure was commit word `ffffffff` in fresh record: I assumed encode_record() wrote the commit word, but it only writes bytes 0..35; I need to write `0xC01117ED` in its own final 4-byte write. Fixed commit_record().
Result: all sample areas green: 70/70 wire, journal checkpoints 11/11, recovery 8/8, torn body 5/5, corrupted 5/5, rollover 6/6, endurance 4/4, failures=0.
Feeling: confidence 5/5, frustration 1/5. Annoyed at myself for not noticing encode_record leaves commit erased, but quick fix.
Next: run the full twin to check tag 1 power-cut recovery and energy budget.

## Block 1, run 1 (~min 20)
Doing: run-twin on full firmware after sample suite passed.
Expect: all eleven checks pass, tag 1 recovered=1 energy <=80, fleet survives.
Result: 11/11 checks passed. Tag 1 recovered=1, boot 2 epoch 1728 after the torn commit at page 1 slot 0, energy=75/80, all 6 tags seen/rotated, 57 rogue and 28 replay packets rejected. Graded host suite 139/139. Report: LAB_RESULT passed=1 score=11/11.
Feeling: confidence 5/5, frustration 1/5. Done fast; the flash journal model is actually cleaner than half the vendor HAL stuff I use at work. Zephyr/Renode is mostly hidden behind the fixed main.c, which is fine by me.
Next: session complete on the first twin run.

BLOCK DONE
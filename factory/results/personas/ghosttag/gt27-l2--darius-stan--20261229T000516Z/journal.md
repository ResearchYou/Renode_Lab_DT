# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem mostly by the examples and the worked record (source: problem.md "Persistent journal contract"). It says my TODOs at level 2 are TODO 5 (boot) and TODO 6 (next_payload). The crypto/record helpers are already written.

Worked example I understand: blank flash, first record is page 0 slot 0, magic 52 54 53 47, gen=1, resume=16, erases=0, key = epoch-16 key `2f 2d 37 62...`, CRC `3d da 2e 28`, commit `ed 17 11 c0` written last. Key point from the table: resume epoch is where next boot starts, lease is 16 epochs, on boot newest resume becomes RAM epoch and lease_end = that +16.

Plan: implement ghost_state_boot scanning both pages for newest committed record (highest generation), detect uncertain slot (invalid after newest before first erased), skip +32 if uncertain, then write boot record. Then next_payload just emits 16 times and reserves at lease_end.

Feeling: confidence 1/5, frustration 2/5. C pointers and flash rules are still fuzzy but the examples kind of decode it. Started by writing two helper functions: one to read a 40-byte slot from either page, one to encode+write a record body (36 bytes) then the commit word (4 bytes) as a second write (source: problem.md J4).

Result: typed 28 lines, no check yet. Cost this block 28 min.

Feeling: confidence 2/5. Helper compiles in my head.
Next: write the boot scan in the next block.

BLOCK DONE

## Block 2 (~min 28)
Doing: wrote the journal scan in ghost_state_boot. Read 40-byte slots from both pages until first erased slot, decode valid records, keep highest generation. Then check uncertain slots: after newest to first erased, or only slot 0 of other page if newest is slot 101, or both pages when no valid record (source: problem.md J5, J8). Still return -1 for now because reservation not written yet.

Expect: no check yet, function incomplete. Typed 32 lines, block costs 32 min.

Feeling: confidence 2/5, frustration 2/5. The `first_erased` indexing and slot 101 special case were confusing; I think I copied the rule right.
Next: compute E (skip 32 if uncertain), set state fields, pick slot J6, erase page if needed, write record.

BLOCK DONE

## Block 3 (~min 60)
Doing: finished TODO 5: computed starting epoch (add 32 if uncertain), derived key at E and E+16 by ratcheting, picked next slot (first erased after newest, or other page slot 0 with erase), incremented generation/erase count, set state and wrote the boot record via write_record.

Expect: journal checkpoint 1-3 and fresh boot green; next_payload checks red because still stub -1.

Result: ran check. SipHash 70/70. Journal checkpoints 10/11, normal recovery 6/8, torn body 4/5. The only failures I see are all because ghost_state_next_payload returns -1. Boot recovered torn body and skipped to epoch 64 correctly, and corrupt-record boot skipped 32. Nice.

Feeling: confidence 3/5, relief. First 11 green checks. Typed 35 lines, block costs 35 min.

Next: implement ghost_state_next_payload, then check again.

BLOCK DONE

## Block 4 (~min 95)
Doing: wrote TODO 6 ghost_state_next_payload: NULL/epoch > lease_end check, when epoch == lease_end renew lease (next slot after journal_next, erase other page on slot 101, ratchet key 16 epochs for the record, write record, update generation/lease_end/journal_next), then build payload from epoch_key, increment epoch, ratchet one step.

Expect: check all green, then run-twin should pass.

Result: check PASSED all sample areas (failures=0). Ran run-twin: 11/11 PASS, GHOST_VALIDATION passed=1 ... recovered=1 energy=75/80, ">>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<"!

Feeling: confidence 5/5, happiness 5/5, surprised it worked first try. C is less scary than it looked, the spec examples carried it. Typed 36 lines, block cost 36 min. Done in 4 blocks, 18 runs unused except 1.

BLOCK DONE
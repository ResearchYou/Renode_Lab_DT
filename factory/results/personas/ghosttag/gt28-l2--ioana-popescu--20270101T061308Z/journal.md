# Journal of Ioana Popescu

## Block 1 (~min 20-35)
Doing: read problem.md and ghost_protocol.c. The packet and SipHash checks already pass at level 2, so my TODOs are only TODO 5 (boot) and TODO 6 (next_payload). I added a `reserve_lease` helper that ratchets 16 steps, erases the other page on rollover, writes bytes 0..35 then the commit word in a separate write, and advances generation/lease_end/journal_next. I also filled in `ghost_state_next_payload` to reserve at lease_end, build the payload, then increment epoch and ratchet once.
Expect: compile fine; boot still returns -1, so journal checkpoints fail.
Result: compiled with no warnings/errors; SipHash and wire 70/70; journal areas fail because `ghost_state_boot` is not written yet (it returns -1).
Feeling: confidence 2/5, frustration 2/5. The contract is very long and I used 44 typed lines already on the helper and next_payload, so the block is nearly full.
Next: implement `ghost_state_boot` scan/recover/uncertain-slot logic in block 2.

BLOCK DONE

## Block 2 (~min 35-70)
Doing: implemented `ghost_state_boot` (scan both pages, decode valid records, pick highest generation, detect uncertain slots, skip 32 epochs, ratchet key, set next slot, call `reserve_lease`). First check failed because records had `commit=missing` — I saw `encode_record` does not write the commit word, so I added `write_u32_le(raw + 36, JOURNAL_COMMIT)` before the body/commit writes.
Expect: sample suite and twin pass now.
Result: check passed 100%; run-twin passed 11/11 checks with `GHOST_VALIDATION passed=1 ... recovered=1 energy=75/80` and `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`.
Feeling: confidence 5/5, relief 5/5. The commit-word bug was a nice catch from the journal dump line.

BLOCK DONE


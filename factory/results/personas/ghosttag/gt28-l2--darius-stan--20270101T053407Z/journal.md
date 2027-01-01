# Journal of Darius Stan

## Block 1 (~min 0)
Read the task and skimmed for examples (source: problem.md "Persistent journal contract" and worked examples). Level 2 says TODO 5 = boot, TODO 6 = next_payload; TODOs 1-4 are already done in the starter.
Wrote a helper `reserve_lease` that ratchets 16 epochs forward, encodes the record, writes bytes 0..35 then the commit word, and rolls over to the other page (erase + erase_count+1) when the current page is full (source: problem.md pseudocode "reserve a lease" and "Lease rules as a table").
Expect: nothing yet, boot still returns -1 and next_payload is empty.
Feeling: confidence 2/5, frustration 2/5. C is weird but the pseudocode looks like Python loops.
Next: write the boot scan (find newest valid record by generation, detect uncertain slot, skip 32) and next_payload.

## Block 2 (~min 38)
Doing: added the scan loop in `ghost_state_boot`. It stops each page at the first erased slot, keeps the valid record with the highest generation, and marks `uncertain` when there is an invalid non-erased slot after the newest record (or any non-erased slot if none is valid) (source: problem.md "uncertain slot" and pseudocode).
Expect: still returns -1, so no check yet.
Feeling: confidence 2/5, frustration 3/5. Lots of long `storage->read` lines, easy to typo.
Next: fill in the state from the best record, skip 32 epochs when uncertain, set `journal_next`, call `reserve_lease`, then `ghost_state_next_payload`.

## Block 3 (~min 70)
Doing: finished boot: load best record or derive epoch-0 key, advance 32 ratchet steps if uncertain, set `journal_next` to the first erased slot (or a rollover marker `0x80000000 | other_page`), then call `reserve_lease` (source: problem.md "Lease rules as a table", worked example with slot 101).
Expect: should compile except next_payload still returns -1.
Feeling: confidence 3/5, frustration 2/5. I think the offset 0x80... marker is a bit hacky but the header says journal_next is free for implementation.
Next: write `ghost_state_next_payload`, then run `check`.

## Block 4 (~min 99)
Doing: `ghost_state_next_payload` rejects NULL/over-lease, reserves when epoch == lease_end, builds the payload from `epoch_key`/sector/epoch, then epoch += 1 and one ratchet step (source: problem.md pseudocode).
Expect: sample suite should pass if my journal scan is right.
Feeling: confidence 3/5, nervous about the sample suite.
Next: run `check`.

## Block 4, check 1 (~min 111)
Doing: ran `check`.
Result: compiler failed with `may be used uninitialized` for `best.resume_epoch`, `best.generation`, `best.erase_count` and `best.epoch_key` (source: compiler error). Fixed by changing `struct journal_record best, rec;` to `best = {0}`.
Expect: compiles now, sample suite will run.
Feeling: confidence 2/5, frustration 3/5. The compiler is picky about the struct even though I only use `best` when `have` is true.
Next: run `check` again.

## Block 4, check 2 (~min 112)
Doing: reran `check`.
Result: 104 passes, 5 fails. Every journal record says `commit=missing` and the worked record got `ffffffff` at bytes 36..39. Right: `encode_record` only sets magic, fields, key and CRC, and `memset`s the rest to 0xff; I wrote those 0xff bytes as the commit word. Added `write_u32_le(raw + JOURNAL_COMMIT_OFFSET, JOURNAL_COMMIT);` before the writes (source: worked record / journal dump).
Expect: all sample checks green now.
Feeling: confidence 4/5, a bit annoyed I didn't notice the helper didn't write the commit word.
Next: `check` again.

## Block 4, check 3 (~min 113)
Doing: reran `check` after the commit-word fix.
Result: 109/109 sample checks pass, object inspection accepted the file.
Expect: twin swarm should pass all 11 checks; maybe the full run has extra corruption cases.
Feeling: confidence 4/5, excited to see the verdict.
Next: submit to the twin with `run-twin`.

## Block 4, run 1 (~min 120)
Doing: submitted to the digital twin.
Result: 11/11 checks passed, `GHOST_VALIDATION passed=1 ... recovered=1 energy=75/80`, fleet survived. Read verdict from the report.
Feeling: confidence 5/5, relief. The C syntax was annoying but the journal pseudocode was just loops and arrays.
Next: done.
BLOCK DONE


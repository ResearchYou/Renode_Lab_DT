# Journal of Cristian Neagu

## Block 1, start (min 0)
Skimmed problem.md, mostly the journal table and pseudocode. Only TODOs 5 and 6, boot and next_payload. Helpers crc32/encode/decode/all_erased already there. Plan: implement boot scan with uncertain-slot skip, reserve_lease writing 36 bytes then commit, then next_payload. Feels doable fast: confidence 4/5, frustration 1/5.

## Block 1, check 1 (~min 4)
Did: wrote boot/journal scan/reserve and next_payload, then ran check.
Result: compile error -Werror=maybe-uninitialized on best in boot.
Feeling: confidence 4/5, frustration 1/5. Classic C compiler nit.
Next: zero-init best and rerun check.

## Block 1, check 2 (~min 8)
Did: zeroed best, ran check again.
Result: 102/107 pass, all journal checkpoints pass. Failures all show commit=missing; the commit write is writing 0xff because encode_record doesn't fill bytes 36..39. Dumb bug, should have written the commit word into the buffer before writing it.
Feeling: confidence 4/5, frustration 2/5. Almost green.
Next: put JOURNAL_COMMIT at raw+36 and rerun check.

## Block 1, check 3 + run 1 (~min 15)
Did: added write_u32_le(raw+36, JOURNAL_COMMIT), ran check again then run-twin.
Result: check 0 failures. Twin passed 11/11, energy 75/80, recovered=1, 528 valid packets. Leaderboard points secured on first twin run.
Feeling: confidence 5/5, frustration 1/5. Good loop: check caught the commit bug fast.
Next: done, maybe write feedback if asked.
BLOCK DONE


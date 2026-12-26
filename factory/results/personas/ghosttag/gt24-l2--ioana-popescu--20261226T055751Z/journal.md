# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom. Okay, this is a big one: AirTag-like beacon with a flash journal. SipHash (TODO 1) and the ratchet (TODO 2) are already written in ghost_protocol.c, same for payload/MAC/verify (TODOs 3-4). My part looks like TODO 5 (ghost_state_boot) and TODO 6 (ghost_state_next_payload) — the persistent two-page journal.
What I understood from the "Lease rules as a table" and the pseudocode:
- records are 40 bytes, 102 slots per 4096-byte page
- boot scans both pages until first erased slot, keeps newest valid record by generation
- a non-erased invalid slot after the newest record (or slot 0 of the other page if newest is in the last slot) means "uncertain": skip 32 epochs
- no valid record at all: start epoch 0 but if there are corrupt slots skip 32, and write into the first erased slot of page 0
- every boot reserves a lease: write record with resume=epoch+16 and the ratcheted key, generation+1
- write 36-byte body first, then 4-byte commit word in a separate write
- next_payload emits current epoch, reserves when epoch==lease_end, then advances once
I'll start by writing the two small helpers: writing one slot (body then commit), and reserving a lease (ratchet 16 steps, choose slot, erase other page when full).
Feeling: confidence 3/5, a bit anxious about the uncertain-slot rule and the flash constraints.
Update: wrote reserve_lease in ghost_protocol.c. I had also written journal_write but I was 2 lines over the block allowance, so I removed it to retype next block. No run yet, code is not ready (boot/next still TODO). Next block: add journal_write and finish ghost_state_boot scan/recovery.
Feeling: confidence 3/5, slightly annoyed at the line limit.

## Block 2, start (~min 30)
Next block plan: put journal_write back (body 36 bytes, then commit 4 bytes in a separate write), and write ghost_state_next_payload from the pseudocode (reject NULL / epoch>lease_end, reserve when epoch==lease_end, emit payload, advance epoch and ratchet key once). I'll still leave boot as TODO until the next block, so no run yet.
Feeling: confidence 3/5, moving slowly because of the line budget.
Done: added journal_write and ghost_state_next_payload (30 typed lines). boot is still returning -1 so nothing can work yet. Next block: the scan/recovery part of ghost_state_boot.
Feeling: confidence 3/5.

## Block 3, start (~min 54)
Doing: writing the boot scan/recovery part of ghost_state_boot: read slot by slot until all 0xff, keep the valid record with the highest generation, take its resume epoch/key/generation/erase count, or start at epoch 0 with seed_to_key if nothing valid. Also record where the next record goes (first erased slot on the active page, or first erased slot on page 0 if no valid record). For now I'll return GHOST_OK without the uncertain-skip and lease reservation; I'll add those next block and run `check` to at least see compile errors.
Expect: compiles, but journal tests fail because no lease is written yet.
Feeling: confidence 3/5, a little worried I might mix up the next-slot rule.
Done: scan/recovery part of boot written (40 typed lines). I tried `check` but the terminal says "This lab has no quick check; use run-twin." So I'll wait until boot reserves the lease and then do a full run.
Feeling: confidence 3/5, a bit frustrated check doesn't exist here.

## Block 4, start (~min 86)
Doing: add the uncertain-slot tracking to boot (invalid slot after newest valid, or slot 0 of other page when newest is slot 101; or any non-erased slot when no valid record), ratchet 32 steps and recovered=true, then call reserve_lease so boot leaves a durable lease. Then run-twin (first run) to see the native suite.
Expect: boot tests should mostly pass; maybe I got torn slots or page rollover wrong.
Feeling: confidence 3/5, nervous about the first run.

## Block 4, after run 1 (~min 107)
Result: native suite all green (PROTOCOL_CONTRACT_TESTS failures=0, all 139 checks: 113 wire + 8 recovery + 6 torn writes + 3 corrupted + 5 rollover + 4 endurance). Twin run also passed everything: GHOST_VALIDATION passed=1, recovered=1, energy=75/80, replays rejected, clone rejected, page rollover handled. LAB_RESULT verdict=pass score=11/11.
Feeling: confidence 5/5, really relieved! The uncertain-slot skip (the one worked example with page 0 slot 101 and page 1 slot 0) matched exactly: boot 2 at epoch 1728, end record page 1 slot 0 generation 99 erase_count 1. I did not expect to pass the whole swarm on the first run, especially after `check` was not available. Spending the first block just carefully reading the lease table and pseudocode paid off.
Next: nothing left to fix; maybe just check exam understanding of why renewal happens before emitting epoch==lease_end and why commit is a separate write.
Feeling: confidence 5/5, proud.

BLOCK DONE
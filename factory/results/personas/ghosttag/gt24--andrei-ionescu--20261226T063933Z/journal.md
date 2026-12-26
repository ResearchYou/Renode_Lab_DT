# Journal of Andrei Ionescu

## Block 1 (~min 20)
Doing: read the starter (`main.c`, `ghost_protocol.h`, `ghost_protocol.c`, tests) before the problem statement, like I always do. Honestly the Zephyr button code is tiny; the real work is all in `ghost_protocol.c`. SipHash-2-4 and the ratchet are already written, which is nice. I wrote the v3 packet builder (EID with domain 0x45, MAC key via the existing `mac_key`, SipHash over bytes 0..19), plus the two-page journal scan/recovery and `reserve_lease` with the torn-slot uncertainty rule (two leases skipped, slot 101 -> other page slot 0 check). Started the verifier and `next_payload` too but pulled them back to stubs to stay inside this block's typing allowance; I'll finish them first thing next block.
Expect: packet vector and worked 40-byte record should match; verify still returns false and next_payload returns -1 until next block.
Result: haven't run `check` yet (over pace after writing; trimmed back to 136 lines).
Feeling: confidence 3/5, frustration 2/5. The pseudocode is clear but the uncertainty rule around the last slot of a page is fiddly; I think I got the "torn slot before newest is not uncertain" part right with `last_bad > best_slot`. Also not used to counting typed lines; in Keil I just paste a whole file.
Next: restore `ghost_verify_payload` (16-bit company ID compare, epoch bound, constant-time EID+MAC diff) and `ghost_state_next_payload`, then run `check`.

## Block 2, pre-check (~min 40)
Doing: restored `ghost_verify_payload` (compare company ID as 16-bit LE bytes, version 3, epoch <= 1000000, recompute ratchet key/EID/MAC using sector from bytes 8..11, single XOR-accumulator compare over all 16 EID+MAC bytes) and `ghost_state_next_payload` (reject NULL, reject epoch > lease_end as corrupt, reserve at lease_end, emit current epoch, advance epoch and ratchet once).
Expect: SipHash, ratchet, packet vector and verify checks pass. Journal unknown; if anything fails it will be in the recovery/rollover logic.
Result: `check` is not available in this lab ("no quick check; use run-twin"), so I burned run 1 on the twin: 122/128 pass. Packet/verify all 113 green, normal recovery and endurance green. All 6 failures are the same story — the journal dump shows every slot `commit=missing`, and my reboot treats slot 0 as unusable and starts over from epoch 32. The cause: `encode_record` leaves bytes 36..39 at 0xff, and I wrote `raw+36` (the 0xff bytes) as the commit write instead of `JOURNAL_COMMIT`.
Fix: added `write_u32_le(raw + JOURNAL_COMMIT_OFFSET, JOURNAL_COMMIT);` before the two writes.
Feeling: confidence 4/5, mildly annoyed at the wasted run; that was a silly 1-line bug, the kind I'd catch in 10 seconds with a debugger. On the plus side the recovery logic itself looks right otherwise.
Next: run-twin again (run 2) expecting the journal fixtures to go green and the Renode swarm to actually start.
Result: run 2: all 128 protocol checks pass, firmware builds, Renode reaches 8 s, all 11/11 checks pass, GHOST_VALIDATION passed=1 tags=6/6 recovered=1 energy=75/80. Done.
Feeling: confidence 5/5, satisfaction 4/5. The journal/recovery logic was actually clean once the commit-word bug was fixed. Tooling opinion: building the whole gateway Zephyr image every run is slow, and the "check" command advertised in problem.md not existing here was confusing, but byte-for-byte flash dumps on failure are genuinely useful compared to a bare "mismatch".

BLOCK DONE
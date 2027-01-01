# Journal — Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly the examples and the packet table. Saw the worked 28-byte packet and the expected bytes. Ran `check`: SipHash and ratchet already pass, everything else fails because the TODOs are empty stubs. First red line is the 28-byte payload vector. I'll fill the EID and MAC in build_with_epoch_key and stop the starter verify from just returning false.

## Block 1, before check (~min 18)
Doing: TODO 3 and TODO 4. EID input = 0x45 + epoch le32 + sector le32 through SipHash with epoch key. MAC uses mac_key and signs bytes 0..19. Verify checks header bytes 0..1 (company), version 3, flags valid, epoch <= 1,000,000, rebuilds the packet and XORs all 16 EID+MAC bytes so no early exit.
Expect: payload contract vector and valid payload accepted, tamper checks green. Journal still fails since boot is still a stub.
Feeling: confidence 3/5, frustration 2/5. The bytes look doable, the flash journal sounds like the "too hardware" part.
Next: run check and see.

## Block 1, after check (~min 24)
Result: all 70 SipHash and wire contract checks are green now, including the exact 28-byte vector. Journal still all red because boot/next are stubs. Compiler didn't complain, which is nice.
Feeling: confidence 4/5, frustration 2/5. That part felt like normal programming, but the journal dump with offsets and generations is a lot. "Too much text" honestly.
Next: implement ghost_state_boot scan and lease reserve. Need to reread the lease table carefully.

## Block 2, before check (~min 62)
Doing: wrote reserve_lease (ratchet 16, encode record, write bytes 0..35 then commit 4 bytes, handle page rollover with a high-bit "needs erase" flag in journal_next) and ghost_state_next_payload (reserve when epoch == lease_end, emit, then bump epoch and ratchet once).
Expect: compiles. Boot is still the stub returning -1, so journal tests still red.
Result: compiled and inspected OK. Same 39 failures, all because boot returns -1. No compiler errors from splitting write calls or bit flag.
Feeling: confidence 3/5, frustration 3/5. The rollover offset math is fiddly — 4096 / 40 = 102 slots with 16 bytes left over, and I keep having to check whether next resume is +16 or +32.
Next: write the boot scan, torn/uncertain detection and reserve call. Probably next block because of the line allowance.

## Block 3, before check (~min 100)
Doing: TODO 5. Scanned both pages slot by slot stopping at first erased, kept highest generation, detected uncertain slots after the newest (and other page slot 0 if newest is slot 101), skipped 32 epochs when uncertain, set journal_next to first erased slot or rollover sentinel, then reserve_lease.
Expect: most journal tests go green. Maybe a mistake in the uncertain-slot loop or offsets.
Result: 5 failures — the dump shows `commit=missing` / `commit=0x27262524` on every record I wrote. I forgot encode_record leaves bytes 36..39 as 0xff; the commit word constant was never put there. Added one `write_u32_le(raw + JOURNAL_COMMIT_OFFSET, JOURNAL_COMMIT)`.
Second run: all sample areas green, 0 failures. Object inspection accepted.
Feeling: confidence 4/5, frustration 1/5. The commit word bug was obvious once the flash dump showed it — that dump is actually pretty useful.
Next: spend a twin run and see if the whole swarm survives, check tag 1's energy and flash.

## Block 4, before run (~min 101)
Doing: no code changes. Running the twin simulation for the first time.
Expect: sample tests all pass, so hopefully the swarm passes too; worried about the exact flash dump and energy for tag 1, which the sample suite only checks approximately.
Feeling: confidence 3/5, frustration 2/5. Twin runs are expensive (18 total), so if it's red I'll read the log carefully before resubmitting.

## Block 4, after twin run (~min 105)
Result: the twin run passed all 11 checks, 11/11 points. Energy 75/80, power-cut recovery passed at epochs 1680 -> 1728 -> 1744, clone and replay rejected. The gateway logs show tags rotating and the flash journal writes matched the cut points.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it passed first try. Writing the journal from the pseudocode worked, the flash dump from the sample tests was what caught the missing commit word. "Cool sim tho."
Next: done.

BLOCK DONE
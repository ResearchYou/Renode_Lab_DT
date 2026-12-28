# Journal of Sofia Martins

## Block 1 (~min 5)
Read problem.md fully and starter ghost_protocol.c. Level 2, TODOs 5 and 6 only.
Notation I wrote down before coding (from problem.md "Persistent journal contract"):
- Record slot 40 bytes: magic(0..3), gen(4..7), resume(8..11), erases(12..15), key(16..31), CRC32 over 0..31 (32..35), commit(36..39) = 0xC01117ED written in a separate 4-byte write after bytes 0..35.
- 102 slots per 4096-byte page, 16-byte erased tail left untouched (0xff).
- Boot scan each page from slot 0 to first fully-erased slot. Valid record = magic + CRC + commit match. Newest = highest generation.
- Uncertain if a non-erased invalid slot lies between newest valid record and first erased slot on its page (or both pages from slot 0 if no valid record); if newest is slot 101, check slot 0 of other page. If uncertain: epoch += 32 ratchet steps, recovered = true.
- Fresh blank: epoch 0, key = ratchet key at epoch 0, recovered = false.
- Reserve lease: next = epoch + 16 ratchet steps; record gen+1, resume=next, erase count, key for next; append to first erased slot after newest on its page; if page full erase other page (erase_count+1) and use its slot 0; blank -> page 0 slot 0. Write body then commit. Update generation, lease_end=next.
- next_payload: if epoch == lease_end reserve first; emit with current epoch_key; epoch += 1; ratchet key one step.
Words I had to look up: EID, MAC, CRC, SipHash, ratchet, lease, epoch, torn/uncertain slot (all explained in the table). "nRF52840" is not defined in the table but clearly the tag chip. "Zephyr"/"Renode" are just named as tools, not explained; I only see main.c as the fixed application.
Plan: first write the storage helper that writes body then commit, and the reserve helper; then boot scan next.
Did: added static append_record (encode, write 36 bytes, then write commit word in its own 4-byte write) and static reserve_lease (ratchet 16 steps on a copy, rollover erase when journal_next is a page boundary and not 0, write record, update generation/erase_count/lease_end/journal_next). I did not call them yet so check would still fail; no check run this block.
Feeling: confidence 3/5, calm but careful about line allowance (52/60 typed lines already). The rollover offset sentinel (4096/8192 vs 0) is the part I am least sure about; I want to test rollover with check before trusting it.
Next block: write TODO 5 boot scan/uncertainty and TODO 6 next_payload, then run check.

## Block 2 (~min 75)
Did: wrote boot scan (both pages, valid = magic+CRC+commit, newest gen, uncertain detection including slot 101 other-page slot 0, skip 32, fresh key at epoch 0) and next_payload (reserve when epoch==lease_end, emit with epoch_key, ratchet, epoch++). Ran check (check-02.log).
Result: 104/108 pass. All journal checkpoints, normal recovery, torn body, corrupted record pass. Fails only page rollover (got offset 4080 instead of 4096, 0 erases) and 2000-epoch erases (got 0 instead of 1).
Diagnosis from the dump: page 0 slot 101 is at offset 4040, and I set journal_next = 4040 + 40 = 4080, but my rollover test checked offset % 4096 == 0, which is false for 4080 because of the 16-byte erased tail. So it wrote slot "102" at 4080 (in the tail / crossing into page 1? actually first write at 4080 gave magic bad). Fix next block: treat in-page offset >= 102*40 = 4080 as page full, roll to (page+1)%2 and erase; make boot's full-page next value 4080 instead of 4096.
Feeling: confidence 4/5, happy that all recovery/replay of math works, annoyed at my off-by-16 in the page layout (I forgot the erased tail is not a slot).
Next: fix rollover condition and boot next for full page, then check and run-twin.

## Block 3 (~min 95)
Did: fixed rollover test to treat in-page offset >= 102*40 (4080) as page full and roll to (page+1)%2 with erase; boot's full-page next offset now 4080. Ran check (check-03.log): 108/108 sample tests pass, object inspection OK. Then ran run-twin (run-01.log).
Result: GHOST_VALIDATION passed=1, all 11/11 checks pass, energy=75/80, recovered=1, replays rejected, clone rejected, no fatal errors. Output: >>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<
Feeling: confidence 5/5, very relieved. The math (CRC, ratchet epochs, two-lease skip) matched the validator; the only bug was the 16-byte erased tail means a page holds 102*40=4080 bytes, not 4096. The problem statement's table did say "last 16 bytes stay erased", so I should have used 4080 from the start.
Next: session passed; ready to write feedback.json when the harness asks.
BLOCK DONE
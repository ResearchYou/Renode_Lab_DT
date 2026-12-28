# Journal of Sofia Martins

## Block 1, start (~min 0-20)
Doing: read problem.md and firmware/ghost_protocol.c and include/ghost_protocol.h, then ran check once to see the baseline. SipHash and ratchet checks pass (66/70 in "SipHash and wire contract"); the 4 failures are packets with EID/MAC zero, plus all journal TODO areas.
Notes on terms from problem.md table: BLE = Bluetooth Low Energy; EID = ephemeral ID (bytes 12..19); MAC = Message Authentication Code (bytes 20..27); CRC = Cyclic Redundancy Check (bytes 32..35); SipHash-2-4 is a keyed PRF; ratchet = one-way key advance; epoch = 2 s; lease = 16 epochs; EID and MAC are 8 bytes each. "ADR"? Not used. "UPB"/"TA" are just names. One wording I had to reread: "domain-separated" and "constant-time comparison" are both explained in the table, okay. Still unclear to me at first: the "uncertain slot" rule when the newest record is in slot 101 (only slot 0 of the other page counts) — I will write it out carefully before TODO 5.
Math I wrote down before coding TODO 3:
- EID: SipHash(key=epoch_key, msg = 0x45 || le32(epoch) || le32(sector)), 9 bytes, output stored little-endian at out+12.
- MAC: mac_key(epoch_key) XORs bytes 0,7,8,15 with 0x4d,0x41,0x43,0xa7; then SipHash(key=mac_k, msg=out[0..19]), 20 bytes, stored at out+20.
Changed: implemented TODO 3 in build_with_epoch_key: header (company ID 0xF00D little-endian, version 3, flags, epoch, sector) plus EID and MAC as above. I kept the header writes that were already there.
Expect: the worked 28-byte vector 0d f0 03 01 29 00 00 00 07 00 00 00 d2 b4 d1 35 ac c4 fa fa 90 b8 08 d5 21 f7 6c a7 matches once epoch 41 key is computed by the given ratchet, and valid v3 payload might still fail because ghost_verify_payload is still a stub returning false.
Feeling: confidence 4/5 on the EID/MAC maths, frustration 1/5; C bit plumbing is fine so far.
Next: run check to verify TODO 3, then implement TODO 4 (ghost_verify_payload) with a constant-time byte XOR compare and reject epoch > 1000000 and malformed headers.
BLOCK DONE

## Block 2 (~min 20-40)
Doing: ran check after TODO 3. Worked vector and EID tests passed; the only wire-contract failure was "valid v3 payload is accepted" because verify still returned false.
Then implemented TODO 4 in ghost_verify_payload: reject NULL, check bytes 0..1 are company ID 0xF00D little-endian and byte 2 is version 3, check flags is 0 or GHOST_FLAG_DISTRESS, reject epoch > 1,000,000 (source: problem.md "Cryptographic contract" bullet). Then derive epoch key with ghost_ratchet_key, rebuild the expected packet with build_with_epoch_key, and XOR-accumulate expected vs payload bytes 12..27 (all 16 EID+MAC bytes, no early return, source: problem.md table "constant-time comparison").
Result: check now shows SipHash and wire contract 70/70; all 7 wire checks PASS (valid v3 accepted, tampered flags rejected, etc.). Journal areas still 0 because boot returns -1.
Feeling: confidence 4/5, frustration 1/5; the real difficulty is still ahead with the journal.
Next: read the journal pseudocode and sample journal fixtures carefully, write the boot scan/uncertain-slot logic on paper (especially slot 101 corner), then implement TODO 5.
BLOCK DONE

## Block 3 (~min 40-70, 45 typed lines)
Doing: wrote out the lease table and the journal layout in my notes. Key equations:
- reserve: next_epoch = epoch + 16; ratchet 16 steps from current epoch_key using labels epoch+1..epoch+16; record generation = generation+1, resume_epoch=next_epoch, erase_count = current (or +1 if this reserve erases the other page); key = next_key.
- flash writes: encode_record gives bytes 0..35, write those 36 bytes, then write commit bytes ed 17 11 c0 at offset+36 as a separate 4-byte write.
- slot after newest: first erased slot on that page; if none (slot 101 newest) erase the other page, erase_count+1, write slot 0 there.
Implemented a static reserve_lease() helper. I used the top bit (0x80000000) of state.journal_next to remember "erase this page base before writing", because the header says journal_next is free for implementation and tests never read it.
Result: check compiles clean with no warnings; wire area still 70/70; journal still fails because boot is still the stub -1. I marked reserve_lease __attribute__((unused)) for now so -Werror does not complain until boot calls it.
Feeling: confidence 3/5 on journal details; frustration 2/5 because slot 101 / uncertain-slot wording needs careful handling.
Next: implement ghost_state_boot scanning both pages, tracking newest valid record and invalid slots per page, uncertainty rule, 32-step skip, and call reserve_lease; then TODO 6.
BLOCK DONE

## Block 4 (~min 70-110, 60 typed lines)
Doing: implemented ghost_state_boot: scan both pages slot by slot stopping at first erased slot; decode valid records and keep highest generation; keep an invalid[page][slot] table for uncertainty. Uncertainty rules I coded:
- if newest valid at (np, ns): any invalid slot from ns+1 up to first_erased[np]-1; plus if ns==101, slot 0 of the other page if invalid.
- if no valid record: any invalid slot on either page before its first erased slot.
Then if uncertain: 32 ratchet steps (labels epoch+1..epoch+32), epoch += 32, recovered=true.
Slot for reserve: if newest page still has an erased slot, journal_next = that first erased slot; else journal_next = 0x80000000 | other page base. No valid record: page 0 first erased slot, else roll over to page 1. Finally call reserve_lease.
I had trouble fitting the block allowance: my first edit was 63 typed lines, so I merged and removed lines until 60; then gcc -Werror complained newest might be uninitialized, fixed by `newest = {0}`.
Result: journal checkpoints 10/11, normal recovery 6/8, torn body 4/5; remaining failures are all because ghost_state_next_payload still returns -1. The worked record, CRC rejection, every-corrupt checkpoint and torn slot skip all pass now.
Feeling: confidence 4/5, relief. frustration 2/5 at the 60-line allowance bookkeeping.
Next: implement TODO 6 ghost_state_next_payload (reject NULL or epoch > lease_end, reserve if epoch == lease_end, build payload, then epoch += 1 and ratchet one step). Then run check.
BLOCK DONE

## Block 5 (~min 110-130, 18 typed lines)
Doing: implemented TODO 6 in ghost_state_next_payload: reject NULL state/out or epoch > lease_end with GHOST_ERR_ARGUMENT; if epoch == lease_end call reserve_lease; build payload with build_with_epoch_key using current epoch_key/sector/epoch/flags; then epoch += 1 and ratchet_step(key, epoch).
Result: check passed completely, PROTOCOL_TESTS failures=0, all areas 100% including endurance 4/4 and page rollover 6/6. I was surprised it passed first time; I reread the check output twice.
Expect for twin: since sample suite passes, the tag firmware will build and the Renode simulation should run; tag 1 power cut should recover with skipped leases and stay <= 80 energy units; all gateways should accept authorized tags and refuse clone/replay.
Feeling: confidence 4/5, excitement; still worried the graded suite has more corruption fixtures than the sample.
Next: run run-twin and read output/tag-sample.log and output/report.html.
BLOCK DONE

## Block 5, run 1 (~min 130)
Result of run-twin: full graded-style suite passed (all areas 113/113, 8/8, 6/6, 3/3, 5/5, 4/4), Renode reached 8 s, all 11 checks passed, GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=527 rogues=56 replays=28 recovered=1 energy=75/80 void=0, and the final line is >>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<. Energy matches the reference 75/80; tag 1 recovered with the two-lease skip and rollover to page 1 slot 0.
Feeling: confidence 5/5, very happy and relieved that the journal wording I interpreted (uncertain slot, slot 101 special case, erase count) matched the byte-for-byte flash checks.
Next: session complete; write feedback.json if asked.
BLOCK DONE


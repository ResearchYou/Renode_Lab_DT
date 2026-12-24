# Journal of Elena Vasilescu

## Block 1, start (~min 2)
Read problem.md and ghost_protocol.h. The wire contract is a register table I can work with: bytes 0..1 company ID 0xF00D LE, byte 2 version 3, byte 3 flags, 4..7 epoch, 8..11 sector, 12..19 EID, 20..27 MAC over 0..19. Ran `check`: 108 failures, first area is SipHash-2-4 (all 64 vectors got 0). The checkpoints in problem.md give the state words after key setup, round 1, block done and final rounds, so I can check the round function if something is off.
Plan: implement SipHash-2-4 first. I remember the structure: 128-bit state from key, 2 compression rounds per 8-byte block, length in top byte of final block, 4 final rounds after v2 ^= 0xff.

## Block 1, check 3 (~min 50)
Did: wrote SipHash-2-4 (sip_round plus partial final block with length in top byte) and ratchet_step (6-byte input 0x52 || epoch_le32 || lane, both lanes computed before replacing the key).
Result: check reports `[PASS] SipHash-2-4 all 64 vectors match` and `[PASS] ratchet reaches the epoch-16 known answer`. The two checkpoint state words in the problem statement were not needed; the first try matched all 64 vectors.
Still failing: payload EID/MAC (TODO 3/4) and the whole journal (TODO 5/6).
Feeling: confidence 4/5, frustration 1/5. The SipHash checkpoint table is exactly the sort of thing I want for a chip bring-up.
Next: block 2, build_with_epoch_key (EID domain 0x45, MAC key xor mask 0x4d/0x41/0x43/0xa7 on bytes 0,7,8,15) and ghost_verify_payload.
BLOCK DONE

## Block 2, start (~min 54)
Doing: TODO 3 and 4. Build: write header 0..11, EID = SipHash(epoch_key, 0x45 || epoch_le || sector_le) into 12..19, MAC key = epoch_key with bytes 0,7,8,15 xored by 0x4d,0x41,0x43,0xa7, MAC = SipHash(mac_key, out[0..19]) into 20..27. Verify: reject bad company ID (two bytes), version != 3, epoch > 1,000,000; rebuild expected packet and compare EID+MAC with a bitwise OR accumulator (no early exit).
Expect: worked packet vector and verify checks pass.

## Block 2, check 4 (~min 85)
Doing: added EID domain 0x45 over 0x45 || epoch || sector, MAC key xor mask, MAC over bytes 0..19, and verify with header checks, epoch <= 1,000,000, and OR-accumulator constant-time comparison of bytes 12..27.
Result: wire contract area 70/70. Worked packet matched byte for byte on first try: `0df003012900000007000000d2b4d135acc4fafa90b808d521f76ca7`. `[PASS] tampered flags are rejected` still passes.
Still failing: all journal areas (boot stub returns -1 before writing anything).
Feeling: confidence 4/5, frustration 1/5. The crypto part maps cleanly to the contract table.
Next: block 3, journal record format and ghost_state_boot. I want to write out the slot layout and the uncertain/lease logic on paper first.
BLOCK DONE

## Block 3, start (~min 94)
Layout on paper: 4096/40 = 102 slots per page, slot 101 at 4040..4079, tail 4080..4095 stays 0xff. Record: magic@0, gen@4, resume@8, erases@12, key@16..31, CRC32@32 over 0..31, commit@36. Body 36 bytes written first, commit 4 bytes in a separate write.
Plan this block: write path only (append_record, reserve_lease, temporary fresh-only boot) to check the worked 40-byte record. Then block 4 adds the two-page scan, uncertainty and recovery.
The rollover rule I have to be careful about: after writing slot 101, journal_next becomes page_base+4080 (the erased tail offset), and the next append sees slot index 102 -> erases the other page, increments erase_count, writes its slot 0. The record stores the incremented erase count.

## Block 3, check 6 (~min 170)
Doing: added JOURNAL_* constants, slot_erased, record_valid, append_record, reserve_lease, and a temporary fresh-only boot (zero state, key at epoch 0, reserve lease). Left `(void)record_valid(slot); (void)slot_erased(slot);` in append_record only to keep -Werror quiet before the scan exists; will remove it next block.
Result: `[PASS] fresh record matches the worked 40-byte example` — my 40 bytes are identical to the problem statement's worked record (magic, gen 1, resume 16, erases 0, epoch-16 key, CRC 0x282EDA3D, commit ed 17 11 c0). Energy budget check passes too. Everything else still fails because boot ignores the old journal and next_payload is still the -1 stub.
Feeling: confidence 4/5, frustration 2/5. The 80-line allowance forced me to stop exactly here; I hate leaving a temporary call in the write path.
Next: block 4, remove the temporary boot and the `(void)` line, implement the two-page scan, uncertainty rule and ghost_state_next_payload.
BLOCK DONE

## Block 4, start (~min 174)
Doing: full boot scan. For each page stop at first erased slot; keep valid record with highest generation. Track last_invalid[p] while scanning. If found: uncertain = last_invalid[best_page] > best_slot, or (best_slot == 101 and last_invalid[other] == 0). If not found: uncertain = any last_invalid >= 0 on either page, and journal_next = first erased slot of page 0 (or sentinel 4080 if page 0 full). Recovery: found -> use record fields; not found -> key at epoch 0. Uncertain -> 32 ratchet steps, epoch += 32, recovered=true. Then reserve_lease. next_payload deferred to block 5 to stay inside the 80-line allowance.
Expect: journal checkpoints 1/2/3, rollover record positions, corruption recovery checks pass; payload advance checks still fail on the next_payload stub.

## Block 4, check 8 (~min 230)
Doing: fixed GCC -Werror=maybe-uninitialized by zeroing best_key. Implemented ghost_state_next_payload: reject NULL or epoch > lease_end, reserve when epoch == lease_end, build payload, advance epoch once and ratchet key once.
Result: check passes completely: all areas green, failures=0 (70/70 wire, 11/11 journal checkpoints, 8/8 recovery/budget, 5/5 torn, 5/5 corrupted, 6/6 rollover, 4/4 endurance).
Twin run 1: `GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=528 rogues=56 replays=30 recovered=1 energy=35/80`, 10/10 points, `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`. Tag 1 recovered at epoch 48 with trusted journal newest record gen1 resume16, invalid slot at page 0 slot 1, two-lease skip, new record gen2 resume64; energy 35/80.
Feeling: confidence 5/5, frustration 1/5. The trusted flash dump matches the worked example exactly (invalid slot after newest -> +32 skip). One thing I noticed: the twin's recovery dump says the invalid slot had magic 0x00000000, because the cut leaves the rest of the slot with bytes 0x00.. pattern from the test fixture; our code rejects it on magic and CRC, which is right.
Next: session passed; write feedback.
BLOCK DONE


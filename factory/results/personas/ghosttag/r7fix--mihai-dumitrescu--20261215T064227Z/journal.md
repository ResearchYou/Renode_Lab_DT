# Journal of Mihai Dumitrescu

## Block 1, start (~min 0)
Read the whole problem statement twice, the header, the starter `ghost_protocol.c`, `main.c`, and the sample test file. First impressions, in my own words: this is a crypto + flash persistence exercise, and I have never done either. The piece that looks most approachable is SipHash-2-4 because the problem gives full step-by-step checkpoints I can compare against.

Plan for this block:
1. Implement `ghost_siphash24` (TODO 1) carefully from the spec in `problem.md` ("SipHash checkpoints" tells me exactly where a bug would be).
2. Implement `ratchet_step` (TODO 2) since it's just two SipHash calls with domain byte 0x52 and lane 0/1, replacing the key only after both outputs are computed.
3. Run `check` (native sample tests) to see if the SipHash vectors and the ratchet known answer pass before going near the packet/journal logic.

I will use the checkpoint values if the first vector fails. Writing the code now.

### Notes while reading (second pass)
- SipHash-2-4 spec from "SipHash checkpoints": v0..v3 init constants + key words (bytes 0..7, 8..15 little-endian). For each full 8-byte block: v3 ^= m; SipRound; SipRound; v0 ^= m. Last block: b = (len << 56) | remaining bytes (little-endian); v3 ^= b; 2 rounds; v0 ^= b. Then v2 ^= 0xff; 4 rounds; return v0^v1^v2^v3.
- SipRound: v0+=v1; v1=rotl(v1,13); v1^=v0; v0=rotl(v0,32); v2+=v3; v3=rotl(v3,16); v3^=v2; v0+=v3; v3=rotl(v3,21); v3^=v0; v2+=v1; v1=rotl(v1,17); v1^=v2; v2=rotl(v2,32).
- rotate_left is already in the starter; careful: `rotate_left(value, 0)` would shift by 64 (UB), but shifts I use are 13/16/17/21/32.
- ratchet_step: message 6 bytes: 0x52 || next_epoch_le32 || lane. lane 0 -> key[0..7], lane 1 -> key[8..15]. Compute both SipHash results (with the *old* key) into temporaries, then overwrite key. Use write_u32_le/write_u64_le for little-endian.
- Compiler flags: -std=c17 -O2 -Wall -Wextra -Werror. The `__attribute__((unused))` on crc32 is there because TODO stubs don't call it yet; once journal code calls crc32 that's fine (unused attribute on a used function is harmless).
- `ghost_ratchet_key` in the starter already does: seed_to_key, then for current=1..epoch: ratchet_step(key, current). That's the "ratchet from epoch 0 through e" rule.

Doing: TODO 1 + TODO 2 only this pass, then `check`.

### Block 1, after TODO 1+2 (~min 15)
Changed `ghost_protocol.c`: added SIPROUND macro, full `ghost_siphash24` (key setup, full blocks, `(uint64_t)length << 56` tail, 2+4 rounds), and `ratchet_step` (6-byte input with domain 0x52, lane byte, both outputs computed before overwriting key).
Expect: 64 SipHash vectors PASS; "ratchet reaches the epoch-16 known answer" PASS.
Note: tried to invoke `check` but the terminal tool refused ("Permission denied: shell"). I'll carry on writing the remaining TODOs and note this; maybe the terminal comes back or the next block lets me run. Confidence still OK since the SipHash checkpoints in problem.md are explicit and I followed them literally.
Next: TODO 3 + TODO 4 (packet build + verify).

## Block 1, continued (~min 35)
First twin run (`run-twin`, run-01) failed early because boot was still a stub, but it printed the graded suite's area names and one known-answer: epoch 41, sector 7 payload starts `0df0030129000000 07000000` and the full vector is in logs/run-01.log. The graded suite names tell me the hidden tests include: "re-signed wrong company id/version/ephemeral id is rejected", "wrong fleet seed is rejected", "verification does not modify the packet", "unreasonable ratchet epoch is rejected before derivation", "re-signed wrong ephemeral id is rejected", plus torn writes, corrupted record, page rollover, endurance.

## Block 1, TODO 3+4 (~min 45)
Did: build_with_epoch_key (header, EID via domain 0x45 over epoch_le32||sector_le32, MAC key via XOR of bytes 0,7,8,15 with 0x4d,0x41,0x43,0xa7, SipHash over bytes 0..19). Verify rejects bad company ID (2 bytes), version, epoch > 1000000, flags with unknown bits, then compares EID + MAC in constant time.
Hit a compiler error: `memcpy(mac_key, epoch_key, sizeof(mac_key))` in a function where mac_key is a parameter array -> sizeof is 8 (pointer), not 16. Fixed with a named `GHOST_KEY_SIZE 16u` constant. Good lesson.
Result: sample `check` -> wire contract area 68/68, all PASS.

## Block 1, TODO 5+6 (~min 60)
Did: journal scanner (both pages, stops at first erased slot per page, keeps highest generation, flags `uncertain` if any non-erased invalid slot lies between the page's newest valid slot and its first erased slot), boot rules exactly as pseudocode (fresh -> key at epoch 0, recover -> resume epoch/key from record, uncertain -> advance 32 steps and recovered=true), reserve_lease computes next = epoch+16 ratchet steps, appends to first erased slot after newest (skipping torn slots), rolls over by erasing the other page when none, writes body 36 bytes then commit word 4 bytes. next_payload: rejects NULL, epoch > lease_end; reserves when epoch == lease_end; emits; epoch+1 and ratchet.
Bugs: (1) unused static `page_is_blank_erased` -> -Werror; removed. (2) torn-body test failed: my `journal_next` pointed at the slot right after the newest valid record, which was the torn one — writing over it gave a 0->1 bit error. Spec says a torn slot is never rewritten; fixed find_next_slot to scan forward for the first fully erased slot (and only erase/roll over if none).
Result: `check` -> PROTOCOL_TESTS failures=0, 91/91 across all sample areas.
Feeling: confidence 4/5 (sample green), but the graded suite has corrupted-record and rollover-torn checks the sample doesn't. Let me think about those before running the twin again.

### Pondering the hidden corrupted/rollover cases before next run
- Corrupted newest record: e.g. newest valid is record N at slot k, slot k+1 holds a corrupted (bad CRC) record — boot must find record N (highest valid generation), flag uncertain, advance R+32, and on reserve skip the corrupted slot. My scan does that: invalid slot k+1 is between newest valid slot k and first erased slot, so uncertain=true. Good.
- "when the newest record is in the last slot of its page, slot 0 of the other page counts too" — my uncertain check only looks within the page of the newest record (`page_newest` per page). If newest valid is in slot 101 of page 0 and page 1 slot 0 is torn/invalid, I need uncertain=true. My current code doesn't check that! Let me re-read: my scan_page checks invalid slots after page_newest on *that page* only; if page_newest=101, loop is empty, so uncertain stays false. Need special case: if the newest valid record is the last slot of its page and slot 0 of the other page is non-erased and not a valid record -> uncertain.
Also: what about "both pages from slot 0 when no record was found"? If no valid record found, any non-erased slot on either page is uncertain. My code only sets uncertain if page_newest != SLOT_COUNT, which fails for the no-record case. Need to handle that.

Let me re-read my scan code and fix these two gaps.

## Block 1, uncertainty fixes (~min 75)
Did: added two uncertain cases in boot: (a) no valid record anywhere but something non-erased on either page -> uncertain (both pages from slot 0); (b) newest valid is the last slot of its page and slot 0 of the other page is non-erased but invalid -> uncertain. `check` still 91/91.
Expect on next twin run: the graded suite areas torn writes, corrupted record, page rollover, endurance should go green; gateways should see 6 tags rotate, tag 1 reset recovers, replay rejected, energy <= 80.
Next: run-twin (run 2).

## Block 1, twin run 2 (~min 80)
Did: `run-twin` after the uncertainty fixes.
Result: made it through. Host contract suite: SipHash and wire contract 113/113, normal recovery and write budget 8/8, torn writes 6/6, corrupted record 3/3, page rollover 5/5, endurance 4/4, PROTOCOL_CONTRACT_TESTS failures=0. Validator: 9/9 PASS, including `power-cut recovery never reuses a ratchet epoch: recovered_epochs=[16] unique_epochs=5`, `flash and advertising energy stays within budget: units=35/80`, `replays=29`, `rogues=55`. `GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=527 rogues=55 replays=29 recovered=1 energy=35/80`, `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`.
Feeling: confidence 5/5, satisfaction 5/5. The part that frustrated me most was C plumbing, not the crypto: `sizeof` on an array parameter silently returning the pointer size; the unused static helper because of -Werror; and the torn-slot rewrite 0->1 flash bit error. Once I read the pseudocode's "first erased slot after it" carefully and drew the slot diagram on paper the journal logic became clear. The trick I almost missed (and the spec hints at with "when the newest record is in the last slot of its page, slot 0 of the other page counts too") was the cross-page uncertain case.
Next: none — session done. Writing feedback.json.

BLOCK DONE


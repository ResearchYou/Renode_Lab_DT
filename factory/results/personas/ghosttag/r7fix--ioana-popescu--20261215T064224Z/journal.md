# Journal of Ioana Popescu

## Block 1, start of block (~min 0)
Read problem.md top to bottom (long, took a while). It's a hackathon-style task about a "GhostTag" beacon after the internet dies. Only `firmware/ghost_protocol.c` may be edited. Six TODOs in the file:
1. SipHash-2-4
2. ratchet step
3. build packet
4. verify packet
5. state boot (journal recovery)
6. state next payload

Looked at the starter, the header and the sample tests. `read_u32_le`, `read_u64_le`, `write_u32_le`, `crc32`, `rotate_left`, `seed_to_key` are already there. I have never implemented SipHash before; the problem gives "checkpoints" for debugging. The pseudocode for SipHash itself is not in the problem, so I'll write the standard one from memory: four 64-bit state words v0..v3, key words k0,k1 little-endian, v0 = 0x736f6d6570736575 etc., 2 rounds per block, final block with the length in the top byte, then v2 ^= 0xff and 4 rounds, result v0^v1^v2^v3. The checkpoints in problem.md will tell me if I got it right.
Feeling: confidence 3/5, anxiety 3/5.
Next: write ghost_siphash24, then run `check` to see the 64 vectors.

## Block 1, check 1 (~min 15)
Doing: wrote ghost_siphash24 (SIPROUND macro, 2 rounds per block, b = len<<56 | tail bytes, v2 ^= 0xff, 4 rounds, xor). Ran `check`.
Result: all 64 SipHash vectors PASS first time. Ratchet, payload, verify still stubs (expected).
Feeling: confidence 4/5. Surprisingly easy, the checkpoints in problem.md gave me the structure to compare against if it had failed.

## Block 1, check 2 (~min 20)
Doing: ratchet_step (source: problem.md "Cryptographic contract": 0x52 || next_epoch_le32 || lane, lane 0 -> bytes 0..7, lane 1 -> 8..15, copy into new buffer then memcpy). Ran `check`.
Result: ratchet epoch-16 known answer PASS. 66/68.

## Block 1, check 3 (~min 26)
Doing: build_with_epoch_key (EID = SipHash(key, 0x45 || epoch_le32 || sector_le32); MAC key = key with bytes 0,7,8,15 xor 0x4d,0x41,0x43,0xa7; MAC over out[0..19]) and ghost_verify_payload (check company ID two bytes, version, epoch <= 1000000, rebuild expected, xor-accumulate diff of bytes 12..27). Ran `check`.
Result: 68/68 in the wire contract area; payload accepted, EID rotates, tampered flags rejected. Rest fails as expected (stubs).
Feeling: confidence 4/5. "SWAR" xor diff is new to me but straightforward.
Next: the journal. Need to read the "Persistent journal contract" again carefully — a lot of rules (slots, commit word, leases, uncertain slot, page rollover).

## Block 1, check 4 (~min 38)
Re-read problem.md lines 100-198 (journal contract + pseudocode).
Doing: wrote journal helpers. A small struct `journal_pos {present, valid, page, slot, generation, resume_epoch, erase_count, key}` to hold a scanned slot. boot: zero the state, copy storage/seed/sector; for each page scan slot by slot, `break` at first all-0xff slot, keep record_valid check = magic + crc32(bytes 0..31) == stored CRC + commit word at 36..39. Keep the valid record with the highest generation. `uncertain` if any non-erased invalid slot between the newest valid slot and the first erased of its page (and slot 0 of the other page when newest is in the last slot; all used slots of both pages if no record found). If found: epoch = resume, gen, erase_count, key, recovered = true. Else seed_to_key. If uncertain: advance 32 ratchet steps (recovered = true). Then reserve_lease: ratchet 16 steps from epoch_key -> key for next, append record (magic, gen+1, resume = epoch+16, erase_count, key, crc32 over 0..31, write 36 bytes, then 4-byte commit at +36), set erase_count/gen/journal_next; if page's last slot (101) was used, erase the OTHER page and next = other slot 0, erase_count += 1. generation and lease_end updated after the append.
next_payload: reject NULL, reject epoch > lease_end; if epoch == lease_end reserve_lease; emit with build_with_epoch_key; epoch += 1; ratchet_step(key, epoch).
Also removed the __attribute__((unused)) on crc32 since it's used now.
Expect: worked 40-byte record matches; rollover and endurance pass; torn body maybe (I guessed the `uncertain` rule details).
Feeling: confidence 2/5, this is the most intricate part, lots of little rules easy to invert. Also ~200 lines written in one block — that may cost me extra time.
Next: run `check`.

## Block 1, check 4 result (~min 40)
Result: 130/139? Actually summary: wire 68/68, normal recovery 8/8 (!), endurance 4/4 (!) incl. 250 writes and 1 erase, torn body 4/5, rollover 5/6. Two failures:
- torn body: "next record at offset 40, expected past the torn slot at 40". My boot after recovery set journal_next = newest.slot + 1 = the torn slot, writing over it (0->1 bit error). Problem says a torn/invalid slot is never written again, next record goes into the first erased slot after it. Fix: journal_next = end_slot[newest.page] (index of first erased slot on the page, which is past the torn slot).
- rollover: "no erase while page 0 fills: expected 0 got 1". I erased the other page immediately after writing slot 101; the test expects the erase only when the next record actually goes to the other page. Fix: encode a NEED_ERASE flag in the top bit of journal_next (header says journal_next is free), and do the erase lazily at the start of journal_append; erase_count++ before writing the body so the record holds the new count.
Feeling: confidence 3/5, frustration 2/5 — I was close, the dumps made both clear. Nu inteleg why the erase timing matters but ok, the spec says "when that page has none, erase the other page ... and use its slot 0".
Next: rerun `check`.

## Block 1, check 5 (~min 44)
Result: PROTOCOL_TESTS failures=0. All areas pass (68+8+4+5+6). 
Next: `run-twin` to see the real firmware build in Zephyr (warnings are errors there) and the Renode swarm.
Feeling: confidence 4/5.

## Block 1, run 1 (~min 52)
Doing: `run-twin` on the code that passes all sample tests.
Result: Zephyr build succeeded (no warnings). Native suite exit=0. All 9 validation checks PASS: gateways 3/3, all 6 tags seen and rotated, rogue_packets=55 rejected, replay_packets=29 rejected, recovered_epochs=[16] unique_epochs=5, energy=35/80, no fatal errors.
  GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=526 rogues=55 replays=29 recovered=1 energy=35/80
  >>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<
tag-sample.log: first boot epoch=0 lease=16 gen=1 writes=2 units=17; after reset epoch=16 lease=32 gen=2 recovered=1, saves 2 more writes. Looks right.
Feeling: confidence 5/5, relieved. I'm a bit suspicious it went so smoothly, since the graded suite has 139 checks and extra corrupted-record tests I can't run, so I re-checked the "uncertain" logic against the spec text line by line and I think it matches: uncertain = non-erased invalid slot after newest valid on its page; if newest is in slot 101 the other page from slot 0 also counts; no record -> both pages all used slots.
Next: write feedback.

BLOCK DONE
# Journal of Sofia Martins

## Block 1, start (~min 0)
Sitting down with the problem statement. First, vocabulary I did NOT find defined:
- EID (used in "derive the EID", and "keyed ephemeral ID" in the packet table — I assume EID = ephemeral ID)
- MAC ("keyed MAC over bytes 0..19"); probably Message Authentication Code, but the text never says
- CRC / IEEE CRC32 (I have never used CRC; the starter has `crc32()` code, I will trust the worked record `3d da 2e 28` to check my understanding)
- "domain-separated" (used for the MAC key; the concrete XOR mask is given, so I will follow the formula)
- "ratchet" / "ratchet step" (no definition; the code in `ratchet_step` is given so I follow it)
- "generation" appears in the record table without a definition; pseudocode says `generation + 1`, starts at 1 in worked record.

Tried `check` first as the problem says; terminal replied: "This lab has no quick check; use run-twin." Noted (problem says check exists, harness does not offer it here).

Equations I will use, writing them down before coding:
- K_0 = seed_to_key(seed)
- K_e = ratchet applied e times, starting from K_0
- EID = SipHash(K_e, 0x45 || le32(e) || le32(sector))   (9-byte message, 8-byte output -> bytes 12..19)
  Ambiguity: the text says "derive the EID with SipHash over ..." but does not say which key. Only key available is the epoch key K_e; I assume that.
- mask: K_MAC[0]^=0x4d, [7]^=0x41, [8]^=0x43, [15]^=0xa7
- MAC = SipHash(K_MAC, P[0..19]) -> bytes 20..27
- header: bytes 0..1 = 0x0D,0xF0 (0xF00D little-endian); byte 2 = 3; byte 3 = flags; bytes 4..7 = le32(e); bytes 8..11 = le32(sector)

Doing: implement TODO 3 `build_with_epoch_key`.
Expect: `check` not available, so I will test the worked packet (seed 0x0123456789abcdef, sector 7, epoch 41, flags 0x01) via a run.

Result (run 1): the host suite's `complete 28-byte v3 payload contract vector` PASSED, and all the "flags/epoch/sector encoded" checks passed. So my reading of the EID key and MAC construction is right. The only wire failure is `valid payload is accepted` because `ghost_verify_payload` still returns false. All journal areas fail because boot returns -1, as expected. SipHash 64/64 and ratchet pass.
Feeling: confidence 4/5, frustration 1/5. Reading the equations carefully paid off.

Now TODO 4. Expected check: header (company ID bytes 0..1 = 0D F0, version = 3, flags in {0, 1}), epoch <= 1,000,000 before any ratchet, then EID and MAC bytes 12..27 compared with XOR-accumulated difference (no early exit).

Result (run 2): `SipHash and wire contract 113/113` — all tamper, re-signed header, wrong seed, unreasonable epoch and "does not modify the packet" checks pass. Remaining failures are all the journal (TODO 5/6), which is still the -1 stub.
Feeling: confidence 4/5, frustration 1/5. Good checkpoint; journal is the big part.
Next block: read the journal contract and pseudocode very carefully; it is the part where the wording has the most detail, and the table of lease rules is unambiguous so I will implement from the table/pseudocode.

## Block 2, start (~min 21)
Before coding the journal I re-read the persistent journal contract and the sample test file `firmware/tests/test_protocol.c` (allowed to read, it is in the workspace).

Notation from the contract:
- Slot size 40 B, 102 slots/page (offset page*4096 + slot*40), bytes 4080..4095 of each page always 0xff.
- Record: magic 0x47535452, generation, resume_epoch, erase_count, key[16], CRC32 bytes 0..31 at 32..35, commit 0xC01117ED at 36..39.
- Write order: write(body 36 bytes) then write(commit 4 bytes) as two separate calls.
- Lease = 16 epochs. Reserve computes next = epoch + 16, key_next via 16 `ratchet_step` calls with next_epoch = epoch+1, ..., epoch+16 (NOT one call with epoch+16 — ratchet_step hashes the epoch number each step).
- Boot recovery: scan each page from slot 0 until first all-0xff slot. Keep valid record with max generation. `recovered = true` whenever a valid record is found (even a clean reboot, confirmed by sample checkpoint 2). If none found: key = seed_to_key(seed), epoch=0, generation=0, erase_count=0, recovered=false.
- Uncertain: invalid non-erased slots AFTER newest valid on its page, up to first erased slot; if newest is in slot 101, other page's slot 0 also counts if non-erased and invalid. If no valid record, any non-erased invalid slot before first erased on either page counts. Uncertain => epoch += 32 ratchet steps, recovered = true.
- Reserve placement: first erased slot on newest record's page; if page has none (full), erase other page (erase_count+1) and write its slot 0. With no valid record: first erased slot on page 0; sample checkpoint 3 (corrupt slot 0 and 1 on page 0) expects new record at offset 80 = slot 2, so it really is "first erased after the corrupt slots on page 0".

Two wording ambiguities I had to resolve:
1. Does the `erase_count` field in a new record include the erase just done during that same reserve? The field is called "cumulative erase count"; I will increment `state.erase_count` BEFORE encoding the record, so the record stores the new count. (Pseudocode lists the record fields before mentioning the erase, so this could also be read the other way.)
2. `journal_next`: header only says it is free for my use. I will store the absolute offset of the next slot to write, or `GHOST_JOURNAL_SIZE + page` to mean "that page is full, erase the other page next time".

Doing: add `ratchet_advance` and `reserve_lease`, and implement `ghost_state_next_payload` (TODO 6). Boot (TODO 5) stays as the stub for this block; firmware still compiles so I will save my next run for when boot is in.

Result (no run yet): I typed `typing-left` and it said 72 lines, 12 over the 60-line block allowance! I had written both `reserve_lease` and `ghost_state_next_payload`. I deleted the `next_payload` body back to the stub and marked `reserve_lease` `__attribute__((unused))` for now; now 56 lines, block costs 37.3 minutes. Note for feedback: the pace is 30 lines/block but one 20-minute thinking block only fits ~30 lines, so splitting the work across blocks is expected; I should write smaller pieces.
Feeling: confidence 3/5, frustration 3/5 (the line counter surprised me; careful about the hard 60-line cap).
Next block: implement `ghost_state_boot` (TODO 5) scan/recovery/uncertainty and call `reserve_lease`; then in the following block restore `next_payload` and run the twin.

## Block 3, start (~min 58)
Doing: implement `ghost_state_boot` (TODO 5) from the pseudocode. I will add a small `read_slot` helper so the three read sites do not repeat offset arithmetic and error checks. Boot will scan both pages, decode valid records, track first erased slot per page, detect uncertain slots, set journal_next, then call `reserve_lease`. `ghost_state_next_payload` stays a stub until next block so I stay under 60 lines.
Expect: compiles; sample suite journal checkpoints should pass except the ones needing `next_payload`? Actually next_payload stub returns -1 so many still fail, but checkpoint 1/2/3 and fresh-record checks should pass.

Result (run 3): I first typed 81 lines (over 60!) and had to remove the uncertainty re-scan (slots after the newest valid record and the last-slot/other-page slot 0 check) plus the unused `best_slot` variable to land at exactly 60 typed lines / 40 min. It compiled and: fresh boot, worked 40-byte record, fresh lease 0..15, distinct commit write, reboot recovery, energy budget all PASSED. Next failure is just `next_payload` returning -1 because it is still the stub (the "boot during cut aborts" checks pass because boot returns -1 at the cut).
Feeling: confidence 3/5, frustration 3/5; the 60-line hard cap keeps forcing me to split edits, but the incremental check is reassuring.
Next block: restore `best_slot` and the uncertainty re-scan, implement `ghost_state_next_payload`, then run (should pass the whole sample journal suite if my understanding is right).

## Block 4, start (~min 98)
Doing: restore `best_slot` and the uncertainty re-scan I had to cut (slots after the newest valid record up to first erased, and other page slot 0 when the newest is in slot 101), and implement `ghost_state_next_payload` (reserve at epoch==lease_end, emit with current key, epoch++, ratchet one step).
Expect: sample journal suite fully passes, including torn writes, corrupted record, rollover and 2000-epoch endurance.

Result (run 4): EVERYTHING PASSED. Host suite failures=0 (113/113 wire, 8/8 normal recovery, 6/6 torn writes, 3/3 corrupted record, 5/5 page rollover, 4/4 endurance). The simulated swarm reached 8 s and all 11 validation checks passed: tags=6/6, rotated=6/6, valid=527, rogues=55, replays=28, recovered=1, energy=75/80, tag 2 resumed at epoch 3504, clone at epoch 0. Power-cut recovery: boot 1 at 1680, boot 2 at 1728, end record page 1 slot 0 generation 99 resume 1744 erase_count 1. My choice to increment erase_count before encoding was right (erase_count 1).
Feeling: confidence 5/5, relief 5/5, pride 4/5. The equations-first approach worked; the main friction was the 60-line block allowance, not the protocol itself.

BLOCK DONE


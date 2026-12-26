# Journal of Sofia Martins

## Block 1, start (~min 0)
Read `problem/problem.md`, `firmware/include/ghost_protocol.h`, `firmware/ghost_protocol.c`, `firmware/tests/test_protocol.c` and `renode/README.md`.

What I understand:
- Only `firmware/ghost_protocol.c` may be edited.
- SipHash-2-4, `ratchet_step`, `build_with_epoch_key`, `ghost_verify_payload`, `crc32`, `encode_record`, `decode_record` are already written in the starter; TODO 5 and TODO 6 are the missing functions (`ghost_state_boot`, `ghost_state_next_payload`). So this looks like level 2, even though the text describes level 3.
- Journal slots: 40 bytes, body bytes 0..35 written first, then commit `ed 17 11 c0` (0xC01117ED) in a separate 4-byte write to bytes 36..39. 102 slots per 4096-byte page, 16-byte erased tail. Magic little-endian on flash is `52 54 53 47`.
- Worked record check: magic `0x47535452`, gen 1, resume 16, erase count 0, key at epoch 16 `2f2d3762 77c71283 d38c7c5b f0ed5f11`, CRC `3d da 2e 28`, commit `ed 17 11 c0`.
- Boot rules from pseudocode/table:
  * scan both pages until first erased slot each; keep valid record with highest generation.
  * no valid record -> key at epoch 0, recovered=false, generation=0, erase_count=0, epoch=0; if any non-erased invalid slot before first erased on either page then uncertain -> epoch += 32, recovered=true.
  * valid record -> epoch=resume, gen, erase_count, key copied, recovered=true; uncertain if any invalid non-erased slot after newest on its page before first erased; if newest is in slot 101, page 1 slot 0 also counts if non-erased and invalid. Uncertain -> epoch += 32 ratchet steps, recovered=true.
  * reserve lease: `next = epoch + 16 ratchet steps from epoch_key`; append record generation+1, resume=next, erase_count, key for next into first erased slot after newest on its page; if page has no erased slot, erase other page and erase_count++, use slot0; blank/no valid record -> first erased slot on page 0 (slot0 if blank). Then generation++, lease_end=next.
- `next_payload`: reject NULL state/out or epoch > lease_end; if epoch == lease_end reserve lease first; emit payload for current epoch_key; epoch++; ratchet key one step.
- Energy: generation*16 + erase_count*40 + advertisements. Tag 1 budget 80; expected reference 75 = 2 records(32)+1 erase(40)+3 adv.

Commands:
- I typed `check` as the problem says, but the terminal answered: "This lab has no quick check; use run-twin." Note for feedback: problem.md says `check` is available and costs no twin run, but the lab harness refused it. So I must use `run-twin` to compile/test.
- Abbreviations: `EID` is used at line 167/328 without ever being expanded in the Words table ("ephemeral ID" appears in the packet table, so I guess EID = ephemeral ID). `CRC` is also not in the Words table (I know CRC-32 from the pseudocode table only as IEEE CRC32 over bytes 0..31). `MAC` is not in the Words table either, only "keyed MAC over bytes 0..19".

Feeling: confidence 2/5 (C structs/pointers are not my strong side), frustration 2/5 because `check` did not work. Next block: write `ghost_state_boot` and `ghost_state_next_payload` carefully, one slot at a time on the stack (main stack 3072 bytes).

## Block 2, before first run (~min 20)
Did: wrote `reserve_lease`, filled in `ghost_state_boot` and `ghost_state_next_payload` in `firmware/ghost_protocol.c`. I tried to keep the scan one 40-byte slot on the stack at a time. Equations I noted:
- reserve: `next = epoch + 16`; `key_next = R^16(key_epoch)`
- append record: gen+1, resume=next, erase_count, key_next; body write 36 B then commit write 4 B
- uncertain: add 32 ratchet steps to epoch and key, recovered=true
- next_payload: if epoch == lease_end reserve first, emit with epoch_key, epoch++, ratchet one step.
I typed 59 lines this block (typing-left says 39.3 session minutes).
Expect: sample tests (SipHash, packet, record checkpoints, torn body, rollover, endurance) pass; maybe some recovery corner case fails.
Result: run 1 passed everything on the first try. All native suite areas passed (SipHash and wire contract 113/113, normal recovery 8/8, torn writes 6/6, corrupted record 3/3, page rollover 5/5, endurance 4/4). Renode reached 8 s, all 6 tags seen, clone and replay rejected, tag 1 power-cut recovery passed: boot 1 at epoch 1680, boot 2 at epoch 1728, end record page 1 slot 0 generation 99 resume 1744 erase_count 1; energy 75/80 (trusted writes=4 erases=1). Verdict pass score 11/11.
Feeling: confidence 5/5, relief and happiness 5/5. The careful scan rules and the worked record example made the journal layout unambiguous. Still a little surprised it worked first time; the compact lines I typed were 59 of the 60 allowance (39.3 session minutes).
Next: session ended because the fleet survived; write feedback if asked.

BLOCK DONE
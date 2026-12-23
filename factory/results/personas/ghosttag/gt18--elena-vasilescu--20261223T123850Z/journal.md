# Journal of Elena Vasilescu

## Block 1, start (~min 0)
Read problem.md and the header first. Message/register layout I need in front of me:

packet 28 bytes:
 0..1  company 0xF00D LE (0D F0)
 2     version 3
 3     flags
 4..7  epoch LE32
 8..11 sector LE32
12..19 EID  (SipHash key=epoch_key over 0x45||epoch_le32||sector_le32)
20..27 MAC over 0..19 with MAC key = epoch_key with bytes 0,7,8,15 XOR 4D,41,43,A7

ratchet step to next_epoch n:
 input 6 bytes: 52 | n_le32 | lane(0 or 1); lane 0 -> key[0..7], lane 1 -> key[8..15]
 compute both before overwriting the old key.

journal record 40 bytes in 40-byte slots (102/page, 16-byte erased tail):
 0..3 magic 0x47535452 LE (52 54 53 47)
 4..7 generation
 8..11 resume epoch
12..15 erase count
16..31 ratchet key for resume epoch
32..35 CRC32 over 0..31
36..39 commit 0xC01117ED (ed 17 11 c0), written separately after body.

Plan: SipHash-2-4 first (TODO 1), verify 64 vectors with check, then the ratchet (TODO 2).
SipHash order: v3^=m, 2 rounds, v0^=m per 8-byte word; last block b=(len<<56)|bytes; v2^=0xff; 4 rounds; xor.

## Block 1, check 1 (~min 35)
Doing: wrote sip_round, ghost_siphash24 and ratchet_step (two SipHash calls with lane 0/1 before overwriting the key).
Expect: 64 SipHash vectors and the epoch-16 ratchet known answer pass; packet/state tests still fail because TODO 3-6 are stubs.
Result: SipHash all 64 vectors PASS, ratchet epoch-16 known answer PASS. Rest is the stub -1 / zeroed packet. check took about a minute.
Feeling: confidence 4/5, frustration 1/5. Good start; the state machine is the real work.
Next: TODO 3 (packet EID/MAC) and TODO 4 (verify) in block 2.
BLOCK DONE

## Block 2, check 2 (~min 70)
Doing: TODO 3 — fill EID and MAC in build_with_epoch_key. EID input is 9 bytes: 45 | epoch_le32 | sector_le32. MAC key is a copy of the epoch key with bytes 0,7,8,15 XOR 4d,41,43,a7; MAC is SipHash of bytes 0..19. TODO 4 — verify_payload: check company (two bytes) and version, reject epoch > 1000000, ratchet to epoch, rebuild expected packet using payload's own flags/sector/epoch, compare EID and MAC bytes 12..27 with one XOR-accumulated diff (no early exit).
Expect: valid v3 payload accepted, EID changes per epoch, tampered flags rejected; state tests still fail.
Result: SipHash and wire contract 68/68 PASS (valid v3 accepted, EID rotates, tampered flags rejected). Journal areas all still red because boot/next are stubs returning -1.
Feeling: confidence 4/5, frustration 1/5. The crypto half is clean; now the flash journal state machine.
Next: TODO 5 boot scan/validate/lease reservation, then TODO 6.
BLOCK DONE

## Block 3, check 3 and run 1 (~min 115)
Doing: implemented the two-page journal, boot recovery/uncertainty handling, lease reservation (body 36 bytes then commit 4 bytes), and next_payload. Used slot 40 bytes, 102 slots/page, journal_next with high bit as "erase other page first".
Expect: fresh record matches the worked 40-byte example; recovery, torn slots, corruption, rollover and 2000-epoch endurance all pass.
Result: check PASSED failures=0 (all six areas: 68/68, 8/8, 4/4, 5/5, 5/5, 6/6). Then run 1 on the twin: protocol suite exit=0, 6/6 tags discoverable and rotating, clone rejected (rogue_packets=56), replay rejected (replay_packets=30), power-cut recovery recovered_epochs=[16] unique_epochs=5, energy units=35/80 (trusted writes=2 erases=0). GHOST_VALIDATION passed=1, 10/10, ">>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<".
Feeling: confidence 5/5, frustration 0/5. The 40-byte worked record matched byte for byte on the first compile, and the 35/80 energy figure agrees with a fresh boot (1 record = 2 writes = 16 units) plus advertisements.
Next: nothing left; the lab is complete.
BLOCK DONE


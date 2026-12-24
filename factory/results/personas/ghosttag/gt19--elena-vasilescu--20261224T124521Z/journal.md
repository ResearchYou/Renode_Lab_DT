# Journal of Elena Vasilescu

## Block 1, start (~min 0)
Read problem.md first, as usual: I want the register map / message layout before touching code.

Packet, 28 bytes, little-endian:
```
off  size  field
0    2     company ID 0xF00D (0d f0)
2    1     version 3
3    1     flags
4    4     epoch
8    4     sector
12   8     EID
20   8     MAC over bytes 0..19
```
Journal record, 40 bytes per slot, 102 slots/page:
```
0..3    magic 52 54 53 47
4..7    generation
8..11   resume epoch
12..15  erase count
16..31  key at resume epoch
32..35  CRC32 over 0..31
36..39  commit ed 17 11 c0 (written separately, last)
```
CRC32 covers 0..31 only, commit not covered. Writes to bytes 0..35 then a separate 4-byte write at 36..39. Flash only 1->0, erased = 0xff.

Crypto:
- SipHash-2-4, key 16 bytes, little-endian message words.
- ratchet: SipHash(key, 0x52 || next_epoch_le32 || lane) for lanes 0 and 1.
- EID: SipHash(epoch_key, 0x45 || epoch_le32 || sector_le32).
- MAC key: epoch_key XOR (0x4d,0x41,0x43,0xa7) at bytes 0,7,8,15.
- MAC over bytes 0..19.

Feeling: confidence 3/5. The tables are clear; the C callback stuff in struct ghost_storage I'll look at when I get to the journal.
Next: run check to see what fails first, then TODO 1 SipHash.

## Block 1, check 1 (~min 8)
Doing: ran `check` on the untouched starter.
Result: 64 SipHash vectors all fail with got 0, plus everything downstream of the ratchet/payload/journal. Object inspection accepted the starter, so the toolchain works.
Feeling: confidence 3/5, annoyance 1/5. Clear first failure, no build-system noise.

## Block 1, check 2 (~min 25)
Doing: wrote SipHash-2-4 (TODO 1). Added a `sipround` helper with the rotate/add/xor sequence from the SipHash spec, 2 rounds per message block, 4 final rounds, last block carries `length << 56` in the top byte (little-endian rest). About 45 lines.
Expect: all 64 vectors pass, ratchet and payload still fail.
Result: `[PASS] SipHash-2-4 all 64 vectors match`. Ratchet vector fails as expected (stub). Suite 65/70 in that area, 44 failures left overall.
Feeling: confidence 4/5, satisfaction 4/5. SipHash worked first try; the state-word checkpoints in problem.md gave me confidence I had the finalization right.
Next: TODO 2 ratchet_step (domain byte 0x52, lane 0/1), then TODO 3 payload, TODO 4 verify. Need to watch the 20-line/40-min typing budget next block.

BLOCK DONE

## Block 2, check 3 (~min 75)
Doing: implemented TODO 2 ratchet_step (input {0x52, next_epoch LE, lane 0/1}, both SipHash outputs into a temp `next[16]` before copying), TODO 3 build_with_epoch_key (EID = SipHash(key, {0x45, epoch LE, sector LE}); MAC key = key XOR 0x4d/0x41/0x43/0xa7 at bytes 0/7/8/15; MAC over bytes 0..19), TODO 4 ghost_verify_payload (check company ID as two bytes, version, epoch <= 1,000,000; recompute expected packet and XOR-diff bytes 12..27 without early exit). About 50 lines.
Expect: wire contract area all green, journal still red.
Result: SipHash and wire contract 70/70 — exact 28-byte packet and epoch-16 ratchet vector match. Journal area still 0/xx because boot is still a stub.
Feeling: confidence 4/5, satisfaction 4/5. The worked packet matched first time, so my domain separation and MAC key byte positions are right.
Next: TODO 5/6 journal. Need to read the storage callbacks carefully and write a 40-byte slot decoder, CRC check, scan both pages, and reserve logic. Watch stack: decode one 40-byte slot at a time.

## Block 3, check 4 (~min 220)
Doing: wrote the journal. Read the storage scan rules in the contract again before coding:
- slot is erased only if all 40 bytes are 0xff; scan stops at first erased slot of each page;
- valid = magic 0x47535452, commit 0xC01117ED, CRC32 over bytes 0..31 matches;
- keep highest generation; then uncertainty = any non-erased invalid slot between newest valid and first erased on its page, plus slot 0 of the other page if newest is in slot 101; with no valid record, any used slot on either page counts;
- uncertain advances epoch and key 32 ratchet steps; then reserve a 16-epoch lease;
- append target uses a high-bit flag in `journal_next` to say "erase target page first". On write failure I still move `journal_next` past the slot so a torn slot is never rewritten, and I only bump generation/lease_end after the 4-byte commit write succeeds.
- decode one 40-byte slot at a time on stack; no page buffer.
About 230 changed lines, which ate most of the block's time.

Expect: sample suite green, or a pointer/offset bug in rollover.

Result: `PROTOCOL_TESTS failures=0` — all areas green (70/70, 11/11, 8/8, 5/5, 5/5, 6/6, 4/4), object inspection accepted. First try.

## Block 3, run 1 (~min 230)
Doing: `run-twin` after sample suite passed.
Expect: fleet survives, energy under 80.
Result: GHOST_VALIDATION passed=1 sectors tags=6/6 rotated=6/6 valid=529 rogues=56 replays=29 recovered=1 energy=35/80. All 10 checks PASS. Power-cut recovery recovered epoch 16, unique epochs 5, no reuse. 35/80 energy = 2 writes(16) + 0 erases + 19? advertisements units.
Feeling: confidence 5/5, satisfaction 5/5. Everything matched the worked vectors and the twin on the first full run.

BLOCK DONE


# Journal of Elena Vasilescu

## Block 1, before run 1 (~min 12)
Reading. I start with the packet and journal tables, like a register map, and only
then look at the code.

Packet, 28 bytes, verified against the table in `problem.md` and the header comment
in `ghost_protocol.h` - both say the same thing:

```
offset  len  field
0..1     2   company ID 0xF00D, little-endian  -> 0x0D 0xF0
2        1   version = 3
3        1   flags
4..7     4   epoch (LE)
8..11    4   sector (LE)
12..19   8   EID = SipHash(k, 0x45 || epoch_le || sector_le)
20..27   8   MAC = SipHash(k', bytes 0..19)   k' = key XOR {0:0x4d, 7:0x41, 8:0x43, 15:0xa7}
```

Journal: 2 x 4096 pages, 40-byte slots, body 0..35 written first, commit word at
36..39 in a second write. That is a classic two-phase commit on flash, only 1->0,
so the commit word 0xC01117ED can be written on top of 0xFFFFFFFF without an erase.
A record is valid only if commit AND CRC AND magic all check; anything half-written
stays garbage and the CRC will already be wrong. 16-epoch lease, so about 10 records
per page, 20 per pair: 2000 epochs = ~125 leases = ~250 writes and 1 erase. That lines
up with the stated 252 writes / 1 erase.

Lease bookkeeping written out before coding, because the torn cases are the whole
point:
- boot, newest valid record at end E: resume at E, then reserve another 16 -> E+16.
  If there is any non-erased invalid record after the newest valid one, the resume
  epoch was probably already in use -> start at E+32.
- fresh boot: epoch 0, record epoch 16.
- reserve := make next record at (epoch+16) and emit from epoch itself.

SipHash is the part I'm least sure of; I'll take it slowly and lean on the public
8-vector table.

## Block 1, run 1 (~min 21)
Doing: writing SipHash-2-4, the two-lane ratchet, the payload builder and strict
verify (steps 1-4). Message is assembled in a buffer: byte 0x52, then next_epoch LE,
then the lane, for the ratchet; 0x45/epoch/sector for the EID.
Expect: the 8 vectors and the ratchet known answer pass, payload round-trips.
Feeling: confidence 3/5, frustration 2/5. SipHash needs care with the length byte.
Next: run and see.

## Block 1, end of block (~min 21+) - no run
I was told my 311 changed lines already ate the 140 minutes, so the block ends
without a run. That is a lot more than I meant to type in one go.

What is in place, checked by eye only:
- `ghost_siphash24`: v0..v3 seeded from key and the four constants, eight 8-byte
  blocks with 2 rounds between them, last word = tail bytes with length<<56, final
  block 2 rounds then v2 ^= 0xff, four more rounds, XOR back.
- `ratchet_step`: 6-byte message 0x52 + epoch LE + lane, lane 0 and 1, then both
  results written back (`write_u64_le` puts the 64-bit halves out in LE).
- `build_with_epoch_key`: header, EID (0x45 domain), MAC key = key XOR 4d/41/43/a7
  at bytes 0/7/8/15, MAC over bytes 0..19.
- `ghost_verify_payload`: header and >1,000,000 checks, then one XOR/OR compare of
  EID and MAC.
- Journal: CRC32 over the 40-byte record (0..35 per the table), body write then
  commit word, slot = generation % 102, page = generation / 102 % 2. Boot scans
  all 204 slots, keeps the newest valid record, adds 32 epochs if any non-erased
  invalid record follows, erases the other page when moving into it, then reserves
  a lease. `next_payload` reserves when only one epoch is left.

Things I would look at first on the next block:
- the endurance test wants <=32 writes: my first payload comes from slot 0 of the
  reserved lease, so 256 epochs should be exactly 32 writes; the fence at slot 102
  lines up with lease 16 and slot 0, so the erase should not trigger early.
- boot still computes `newest_generation` but never uses it. It also recomputes the
  epoch key at the end, which is redundant.
- the reboot energy check is 80 units: boot only reserves and main writes once, so
  it should be far under, but the remaining garbage after the newest valid record
  must NOT be counted as valid.

Feeling: confidence 2/5, frustration 2/5. There is a lot that has never been compiled.
Next: compile and chase errors at a saner pace.

BLOCK DONE


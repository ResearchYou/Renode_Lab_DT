# Journal of Elena Vasilescu

## Block 1, start (~min 0)
Read `problem/problem.md`, the header and the starter. The fixed 28-byte packet table is clear: company ID 16 bits at 0..1, version 3 at byte 2, flags at 3, epoch LE32 at 4..7, sector LE32 at 8..11, EID 8 bytes at 12..19, MAC 8 bytes at 20..27. Two SipHash lanes with domain byte 0x52 for the ratchet, domain 0x45 for the EID, MAC key is epoch key XORed at bytes 0,7,8,15 with 0x4d,0x41,0x43,0xa7.

Ran `check` untouched: 95 failures, first 64 are SipHash vectors all returning 0. So start with TODO 1.

SipHash-2-4 state I will use (canonical, checked against the checkpoint table in problem.md):
```
v0 = 0x736f6d6570736575 ^ k0
v1 = 0x646f72616e646f6d ^ k1
v2 = 0x6c7967656e657261 ^ k0
v3 = 0x7465646279746573 ^ k1
full 8B block m: v3 ^= m; 2 rounds; v0 ^= m
last = (len << 56) | remaining bytes LE
v3 ^= last; 2 rounds; v0 ^= last; v2 ^= 0xff; 4 rounds
result = v0 ^ v1 ^ v2 ^ v3
```
Doing: added static `sip_round` and implemented `ghost_siphash24`.
Expect: all 64 SipHash vectors pass; ratchet still fails (stub).

Result: all 64 SipHash vectors green on first try. Remaining failures: ratchet KAT, payload, and all journal tests (boot still returns -1). Feeling: confidence 4/5, frustration 1/5 — the crypto arithmetic was the part I know how to check against checkpoints; the journal rules are a lot of state-machine bookkeeping and I still need to read the sample tests carefully before touching TODO 5/6.
Next: TODO 2 ratchet, then TODO 3/4 packet and verification, one step at a time with `check` after each.

## Block 2, start (~min 49)
Doing: TODO 2 ratchet: 6-byte input 0x52 || next_epoch LE32 || lane, two SipHash calls into a temporary next_key, copy old key only after both outputs (source: problem.md "Cryptographic contract"). Also TODO 3: header bytes 0..11, EID = SipHash(epoch_key, 0x45 || epoch LE32 || sector LE32) into 12..19, MAC key = epoch_key XOR {0:0x4d, 7:0x41, 8:0x43, 15:0xa7}, tag = SipHash(mac_key, out[0..19]) into 20..27.
Expect: ratchet KAT and the exact payload check go green; verification still fails (TODO 4 stub rejects everything).

Result: ratchet epoch-16 known answer passes (`2f2d376277c71283d38c7c5bf0ed5f11`), and the payload builder now produces `0df0030100000000070000006b515904cd5a83d02dc562f4038778d7`. The "valid v3 payload is accepted" check still fails because `ghost_verify_payload` is the stub returning false, as expected. Feeling: confidence 4/5, frustration 1/5. The domain separation and the XOR-augmented MAC key are easy to get subtly wrong; the known-answer byte dump is a good sanity check.
Next: TODO 4 verification — header checks, epoch <= 1,000,000, constant-time EID and MAC comparison, then verify the payload check goes green.

## Block 3, start (~min 89)
Doing: TODO 4. Check company ID as two bytes 0x0d, 0xf0 and version byte 3; reject epoch > 1,000,000 before ratcheting. Recompute the expected packet from the seed, epoch, sector and received flags, then XOR-compare bytes 12..27 into a single diff accumulator and return diff == 0 (source: problem.md "Cryptographic contract").
Expect: "valid v3 payload is accepted" passes and all tamper checks pass. Journal state functions still stubs.

Result: wire area 68/68. Rows/vectors all green including "valid v3 payload is accepted" and "tampered flags are rejected". Feeling: confidence 4/5, frustration 1/5. Good milestone: crypto and framing are behind me.
Next: read the journal tests and the boot stub carefully. Two-page flash slot arithmetic, first-erased-slot scanning, uncertain flag, lease reservation. This is the part where I need the register-map equivalent: slot layout and write ordering table.

## Block 4, start (~min 129)
Read the sample tests for torn body, corrupted record and rollover. Slot layout as a memory map: 102 x 40-byte records per 4096-byte page; record fields magic@0, gen@4, resume@8, erases@12, key@16..31, CRC@32, commit@36. Commit is a separate final 4-byte write; body write is 36 bytes.
Doing: added journal constants/helpers (`slot_is_erased`, `record_is_valid`, `append_record`, `reserve_lease`), implemented `ghost_state_boot` (scan both pages stopping at first erased slot, highest generation wins, uncertainty after newest valid advances 32 epochs, fresh key at epoch 0, always reserve a lease) and `ghost_state_next_payload` (guard NULL/epoch > lease_end, reserve when epoch == lease_end, emit, increment epoch, ratchet once).
Expect: fresh record matches the worked example, rollover erases page 1 once, torn/corrupt tests pass. Possible tricky point is uncertain-slot range and skipping an invalid slot when appending.

Result: all sample areas pass, 68/68 + 8/8 + 4/4 + 5/5 + 5/5 + 6/6, failures=0. The worked 40-byte record matched byte for byte on the first try, which is reassuring for the CRC/commit ordering. Feeling: confidence 4/5, frustration 1/5.
Next: run the full twin simulation to check rotation, clone/replay rejection and tag 1 recovery within the 80-unit energy budget.

## Block 4, twin run (~min 129, after check)
Doing: `run-twin` on the passing sample suite.
Expect: gateways rotate all 6 tags, clone and replay rejected, tag 1 recovers at epoch 16, energy <=80.
Result: 10/10 checks passed. `GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=528 rogues=56 replays=29 recovered=1 energy=35/80`. Tag 1 resumed at epoch 16 after the reset, no epoch reused. Zephyr build succeeded with 52112 B flash / 18544 B RAM used.
Feeling: confidence 5/5, frustration 1/5. The energy number 35/80 matches 2 records x 16 units + 1 erase? No, erases=0, writes=2 -> 32 plus 3 advertisements? Actually the `units=35` at that boot: generation 2 x 16 = 32 + 3 advertisements = 35, consistent with the energy table.
Next: session target met. Wait for feedback request.

BLOCK DONE
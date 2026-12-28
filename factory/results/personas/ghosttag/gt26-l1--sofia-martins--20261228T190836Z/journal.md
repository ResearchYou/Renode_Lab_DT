# Journal of Sofia Martins

## Block 1, ~min 0-20
Doing: read `problem/problem.md` all the way through, then `firmware/include/ghost_protocol.h` and `firmware/ghost_protocol.c` (source: workspace). Wrote the wire layout and the crypto equations in my notebook before touching code:
- packet = [0..1]=0xF00D LE, [2]=3, [3]=flags, [4..7]=epoch LE, [8..11]=sector LE, [12..19]=EID, [20..27]=MAC over bytes 0..19.
- ratchet: next_epoch; input = 0x52 || next_epoch_le32 || lane (6 bytes), lane 0 -> key[0..7], lane 1 -> key[8..15], both computed before replacing old key.
- EID: SipHash(epoch_key, 0x45 || epoch_le32 || sector_le32), stored LE at out+12.
- MAC key: copy epoch_key, XOR byte0^0x4D, byte7^0x41, byte8^0x43, byte15^0xA7; MAC = SipHash(mac_key, out[0..19]).
- verify: constant-time compare all 8 EID + 8 MAC bytes (accumulate XOR, no early return); reject bad header/epoch > 1,000,000.
Ran `check` once (no twin run) to see the baseline: 1/70 pass (`tampered flags are rejected` passes only because verify always returns false right now). Full log is `logs/check-01.log`.

Terms I did not find defined in the statement, noted for the TA/lab feedback:
- "SipHash-2-4": the statement says "canonical" and gives one empty-message vector and state checkpoints, but does NOT list the four initial state constants (`v0..v3`), the rotation amounts (13,16,32,17,21,32?) or where the standard constants come from. The checkpoints show values *after* key setup (`v0=7469686173716475...`), so I cannot read the initial constants off the page. I will ask hint 2 next block rather than guess.
- "SipRound", "compression rounds", "final rounds" are used as if known.
- "EID" and "MAC" are defined in the words table, good. "BLE advertisement" is defined, but "4 different epochs in 8 seconds" vs "epoch = 2 seconds" is worth re-reading later.
- The bit about `flags`: "The byte is GHOST_FLAG_DISTRESS or 0, as passed to your function" — verify must check payload[3] too, and the sample's pass on tampered flags currently is vacuous.
Result: check red as expected, 69 failures; no code changed yet.
Feeling: confidence 2/5 (the packet/ratchet maths is clear to me), frustration 2/5 (annoyed that SipHash constants are missing from an otherwise literal spec).
Next: ask hint 2 for SipHash details, then write `ghost_siphash24` and test the 64 vectors.

## Block 2, check 2 (~min 30)
Doing: asked hint 2. It only reminds me to start with `ghost_siphash24` and that the last block's top byte is the total length mod 256; it did NOT give the missing constants (source: hint 2).
So I derived the four initial state words from the checkpoint "after key setup": the key 00..0f is k0=0x0706050403020100, k1=0x0f0e0d0c0b0a0908, and assuming the standard XOR setup, C_i = checkpoint_i XOR k_i:
C0 = 0x736f6d6570736575, C1 = 0x646f72616e646f6d, C2 = 0x6c7967656e657261, C3 = 0x7465646279746573 (source: problem.md "SipHash checkpoints" + algebra). I guessed the standard rotation amounts (13,16,32,17,21,32); the "round 1"/"block done" checkpoints confirmed them. I implemented `sip_round` and `ghost_siphash24` with the partial last block `b = (length & 0xff) << 56 | leftover bytes` and 2+4 rounds.
Expect: `SipHash-2-4 all 64 vectors match`.
Result: `[PASS] SipHash-2-4 all 64 vectors match` on the first try! Suite 65/70, only the wire/ratchet checks still fail. Typed 28 lines this block.
Feeling: confidence 4/5 (the checkpoint algebra worked and matched), frustration 1/5.
Next: implement `ratchet_step` (TODO 2), test the epoch-16 known answer.

## Block 3, checks 3-4 (~min 40-69)
Doing: implemented `ratchet_step`: 6-byte input `0x52 || next_epoch_le32 || lane`, lane 0 -> first 8 bytes, lane 1 -> last 8 bytes, both SipHash calls on the OLD key, results copied to a temporary `next[16]` and copied back only afterward (source: problem.md "Cryptographic contract").
Expect: epoch-16 known answer passes.
Result: ratchet PASS, worked 28-byte packet PASS, EID binding/rotation PASS. 69/70; only `valid v3 payload is accepted` fails because verify still returns false.
Then implemented `ghost_verify_payload`: check company ID byte-by-byte (`0x0d`, `0xf0`), version 3, flags 0 or 0x01, epoch <= 1,000,000; rebuild expected packet with `ghost_ratchet_key` + `build_with_epoch_key`; compare all 16 bytes EID+MAC (12..27) with one XOR accumulator, no early return (source: problem.md TODO 4 and "constant-time comparison"). Typed 44 lines this block (costs 29.3 min).
Result: `check` passes 70/70, object inspection accepted. Full log `logs/check-04.log`.
Feeling: confidence 5/5 on the native suite, but 3/5 about the twin because the statement says sample passing is not the full graded suite. Mild worry about "reject malformed headers" in a void function, but the sample passes so I left build as is.
Next: run the twin to see the simulated swarm and report.

## Block 4, run 1 (~min 69-89)
Doing: ran `run-twin` on the passed native code. Expected the host suite to pass and hoped the swarm would boot.
Result: host suite expanded to 113/113 checks (all tamper bytes 0..27, re-signed wrong headers, wrong epoch, seed absent, etc.) and all passed. Renode ran the full 8 virtual seconds: gateways saw all 6 tags in epochs 0..3, EIDs rotated, clone rejected (57 rogue packets), replayed epoch-0 packet rejected (27), no fatal errors. Validation: `passed=1 tags=6/6 rotated=6/6 valid=523 rogues=57 replays=27 recovered=0 energy=4/80 void=0`. Report: 8/8 points, task 5/5, `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`. Full log `logs/run-01.log`, report `output/report.html`.
Used 1 twin run (15 left), 0 hints this block.
Feeling: confidence 5/5, relief 5/5. The only friction was the missing SipHash constants and the undefined "SipRound"/"canonical"; once I derived the constants from the checkpoint the maths lined up immediately.
Next: session task complete; write feedback.
BLOCK DONE


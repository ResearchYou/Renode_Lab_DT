# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and ghost_protocol.h, ran `check` to see the baseline.
Result: only "tampered flags are rejected" passes; all 64 SipHash vectors, the
ratchet known answer and the payload vector fail. Expected, TODOs 1-4 are empty.
Words I had to look up in the table: BLE, EID, MAC, SipHash-2-4, ratchet, epoch,
domain-separated, constant-time comparison, flash. Still not defined anywhere:
Zephyr, Renode, "RTOS", "EID" abbreviation is explained, "TA" (assistant I assume).
Ambiguity noted: "canonical SipHash-2-4" is named but the SipRound rotations are
not written in problem.md; the checkpoints only give the state values. I asked
hint 2, it only says to start with TODO 1 and warns the last block holds the
leftover 0-7 bytes with length mod 256 in the top byte. I will use the standard
SipHash-2-4 definition (rotations 13,16,32,21) and check against the given
checkpoint words and the 64 vectors.

Math notes (SipHash-2-4):
- key k0 = little-endian first 8 bytes, k1 = little-endian second 8 bytes.
- v0=0x736f6d6570736575^k0, v1=0x646f72616e646f6d^k0,
  v2=0x6c7967656e657261^k1, v3=0x7465646279746573^k1.
  Check key 00..0f: v0 should be 7469686173716475 (or given).
- SipRound: v0+=v1; v1=rol(v1,13); v1^=v0; v0=rol(v0,32);
  v2+=v3; v3=rol(v3,16); v3^=v2;
  v0+=v3; v3=rol(v3,21); v3^=v0;
  v2+=v1; v1=rol(v1,17); v1^=v2; v2=rol(v2,32).
- each 8-byte block m: v3^=m; SipRound; SipRound; v0^=m.
- final block b = (length & 0xff)<<56 | remaining bytes (little-endian).
- v2^=0xff; 4 SipRounds; result v0^v1^v2^v3.

Plan: implement ghost_siphash24, run `check`, expect 64 vectors + length 0/8
checkpoints to match.

## Block 1, check 1 (~min 8)
Doing: implemented ghost_siphash24 with a static sipround helper.
Expect: 64 vectors pass.
Result: all failed, got e2f98366422204e2 for length 0 instead of 726fdb47dd0e0e31.
Feeling: confidence 2/5, frustration 3/5. My equations looked right.

## Block 1, check 4 (~min 20)
Doing: printed the four state words after key setup and compared with the
checkpoint in problem.md. My v1 and v2 differed from the checkpoint by XOR
0x08 in every byte. Solved it: v1 is XORed with k1 and v2 with k0, not v1^k0
and v2^k1. The checkpoint caught my mistake; "the 16-byte key is two
little-endian words" did not say which IV mixes which key word, so the
checkpoint was the only source for that.
Result: after fixing the two lines, [PASS] SipHash-2-4 all 64 vectors match.
Next block: TODO 2 ratchet_step (6-byte input 0x52||next_epoch_le32||lane).
Feeling: confidence 4/5, frustration 1/5. Typed 46 lines this block, over the
30-line pace, so this block is charged about 31 minutes.

BLOCK DONE

## Block 2, before check (~min 33)
Math before coding:
- ratchet: message = 0x52 || next_epoch_le32 || lane (6 bytes). Key is the
  current 16-byte key. New key half lane 0 = SipHash result LE, lane 1 = second
  SipHash result LE. Compute both into a temp buffer before copying over the old
  key (source: problem.md "Cryptographic contract").
- payload: bytes 0..3 header (0d f0 03 flags), 4..7 epoch LE, 8..11 sector LE.
  EID = SipHash(epoch_key, 0x45 || epoch_le32 || sector_le32) at out+12.
  MAC key = epoch_key with bytes 0,7,8,15 XORed by 4d,41,43,a7; MAC =
  SipHash(mac_key, out[0..19]) at out+20.
Doing: implemented ratchet_step and build_with_epoch_key.
Expect: epoch-16 ratchet known answer and the worked 28-byte packet pass; the
valid-payload test still fails because verify is TODO 4.
Result: 69/70 pass, exactly as expected; the only failure is "valid v3 payload
is accepted" because verify still returns false.
Feeling: confidence 5/5, frustration 1/5. The equations matched the first time.

## Block 2, before check 2 (~min 47)
Doing: implemented ghost_verify_payload. Check header bytes 0..1 against 0xf00d
as two bytes, version 3, flags 0 or 1, epoch <= 1000000. Rebuild expected
payload with the payload's own sector/epoch/flags and compare bytes 12..27
(EID and MAC) into one XOR accumulator, single final test (no early exit).
Expect: 70/70 pass. Ambiguity: the bullet about rejecting epochs is listed
under build_with_epoch_key, but build returns void so I put the rejection in
verify.
Result: 70/70 pass, check passes.
Next: first twin run to see the swarm and whether gateways accept the packets.
Expect: tags transmit, gateways accept, clone/replay refused.

## Block 2, before twin run 1 (~min 50)
Doing: run-twin on the passing level-1 firmware.
Expect: sample suite passes, gateways hear every tag, replay and clone refused.
Result: 8/8 checks pass, all 6 tags seen in every epoch, clone and replay
refused, GHOST_VALIDATION passed=1 ... verdict=pass.
Feeling: confidence 5/5, relief 2/5, satisfied. The full simulation took long
to build/run (around 4 minutes of waiting) but the report was clear.
Next: session target reached at level 1.
BLOCK DONE
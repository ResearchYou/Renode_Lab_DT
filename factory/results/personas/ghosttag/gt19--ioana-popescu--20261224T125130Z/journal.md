# Journal of Ioana Popescu

## Block 1, minute 0 (~min 0-35)
Read problem.md top to bottom (took a while, lots of terms I did not know: SipHash, ratchet, CRC, lease). Opened ghost_protocol.c and the header. The starter already has read/write helpers and seed_to_key, and I copied the shape of the existing helpers for my code.

Did: implemented TODO 1 `ghost_siphash24` from the pseudocode/checkpoints in problem.md, including the partial final block b = (length << 56) | remaining bytes. Implemented TODO 2 `ratchet_step` with SipHash input 0x52 || next_epoch_le32 || lane (lane 0 and 1), writing both halves into a temporary key then copying.

Expect: SipHash all 64 vectors pass and the epoch-16 ratchet known answer passes; wire payload and journal still fail (stubs).
Feeling: confidence 2/5, anxiety 3/5. I am not sure I got the SipRound order right from memory, but I compared with the checkpoints in problem.md.
Next: run `check` and read the first failure.

## Block 1, after check 1 (~min 38)
Result: SipHash-2-4 all 64 vectors match — huge relief! Ratchet epoch-16 known answer also matches. Payload vector fails because EID/MAC are still zero, and all journal tests fail since boot is still a stub returning -1 (GHOST_ERR_STORAGE). The compiler accepted my code on the first try, no warnings.
Feeling: confidence 3/5, less anxious now that the hardest crypto line is green. Still a lot left: payload, verify, journal boot and next_payload.
Next: implement TODO 3 (build_with_epoch_key) and TODO 4 (ghost_verify_payload) in the next block.
BLOCK DONE

## Block 2, start (~min 58)
Did: implemented TODO 3, EID = SipHash(epoch_key, 0x45 || epoch_le32 || sector_le32), MAC key = epoch key XOR 0x4d/0x41/0x43/0xa7 at bytes 0/7/8/15, MAC over bytes 0..19. Implemented TODO 4: reject bad company/version/epoch > 1,000,000, rebuild expected packet with same epoch/sector/flags, compare EID+MAC with XOR accumulator (no early exit) and a constant-time byte compare helper. The `constant_time_eq` and `constant_time_byte_eq` are copied from the idea in the TODO comment.
Expect: payload vector and valid/verify checks go green; journal still fails (boot stub).
Feeling: confidence 3/5, a bit worried about the constant-time helper arithmetic but it compiles logically.
Next: run check.
Result: all 70 wire checks pass (payload vector byte-for-byte, verify accepts valid, tampered flags rejected). Journal area still 0 because boot is stub.
BLOCK DONE

## Block 3, journal implementation (~min 115)
Did: implemented the journal helpers and both state functions. Reading slots one 40-byte slot at a time (remembered stack warning from problem.md). Valid record = magic + CRC32 over bytes 0..31 + commit word. Scan stops at first erased slot per page, keeps highest generation. Uncertain detection follows the pseudocode: invalid non-erased slots after newest record up to first erased, plus slot 0 of the other page when newest is slot 101, or both pages from slot 0 if no record. If uncertain advance 32 ratchet steps. Reserve lease computes next key 16 steps ahead in a temp buffer, appends record body (36 bytes) then separate 4-byte commit, skipping non-erased torn slots, erasing other page only when current page has no erased slot. next_payload rejects NULL / epoch > lease_end, renews when epoch == lease_end, emits, then increments epoch and ratchets once.
Expect: journal checkpoints and rollover/endurance mostly pass; maybe subtle bug in uncertain scanning.
Feeling: confidence 2/5, this journal code is long and I am nervous about the "when newest is slot 101" case.
Next: run check and inspect failures.
Result: PROTOCOL_TESTS failures=0! Every sample area passes, including torn body, corrupted record, page rollover, and 2000-epoch endurance. I was honestly surprised nothing broke on the uncertain scan.
Feeling: confidence 4/5, happy but still nervous about the hidden corruption fixtures and the full Renode twin.
Next: run the twin simulation (run 1) to check the gateway validation and replay/recovery.
BLOCK DONE

## Block 3, after twin run 1 (~min 130)
Result: the twin passed 10/10 on the first full run! All three gateways saw the 6 authorized tags rotating, the clone was rejected (rogues=56), the replay was rejected (replays=29), tag 1 recovered without reusing an epoch (recovered_epochs=[16]), and energy was 35/80. `GHOST_VALIDATION passed=1 ...` and `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<` both printed. The protocol suite also passed all 64 SipHash vectors and the rest.
Feeling: confidence 5/5, very relieved and proud the journal code worked on the first twin run. Only 1 run used, 6 hints untouched.
Next: session goal met; write feedback when the harness asks.
BLOCK DONE


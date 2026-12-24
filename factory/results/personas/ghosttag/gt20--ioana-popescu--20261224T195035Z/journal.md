# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom. Okay, only edit `firmware/ghost_protocol.c`. Six TODOs: SipHash, ratchet, packet, verify, boot/journal, next_payload. I have never done SipHash or flash journals before, but it looks like C with bit operations and arrays, and the problem gives checkpoints and an exact pseudocode. I also read the header and the sample test to see what the functions look like. The starter already has helpers for little-endian reads/writes and crc32. I'll start with TODO 1 SipHash and run `check`.

## Block 1, check 1 (~min 30)
Doing: wrote canonical SipHash-2-4 with SipRound macro, partial final block using fallthrough switch, 4 final rounds (source: problem.md "SipHash checkpoints" and TODO 1, plus the standard SipHash-2-4 constants from memory).
Expect: all 64 vectors pass.
Result: `[PASS] SipHash-2-4 all 64 vectors match` on first try! Everything else fails because it is still TODO stubs.
Feeling: confidence 4/5, relief 4/5. The bit-mixing was fiddly but the checkpoints helped me trust it.
Next: TODO 2 ratchet_step, then TODO 3 packet.

## Block 2, start (~min 40)
Next I'll do TODO 2 ratchet, TODO 3 packet and TODO 4 verify from "Cryptographic contract". Ratchet input is 0x52 || next_epoch LE || lane; compute both lanes before copying. Packet: EID over 0x45 || epoch || sector; MAC key XOR bytes 0,7,8,15 with 0x4d,0x41,0x43,0xa7; MAC over bytes 0..19. Verify checks company/version/epoch, rebuilds expected packet, XOR-compares bytes 12..27.

## Block 2, check 1 (~min 65)
Doing: implemented ratchet, build_with_epoch_key and ghost_verify_payload.
Expect: wire contract 70/70; journal still fails stubs.
Result: SipHash and wire contract 70/70. Ratchet vector, packet vector, tampered flags all behave.
Feeling: confidence 4/5, relieved crypto is done.
Next: implement journal helpers and state boot/next in the next block.

## Block 3, start (~min 80)
Journal time. Two 4096-byte pages, 102 slots of 40 bytes. Slots valid only if magic, CRC and commit all match; erased means all 0xff. I'll write reserve_lease: compute epoch+16 key with 16 ratchets, erase the other page if rolling over (increment erase_count), write bytes 0..35 then commit word at 36..39, update generation/lease_end/journal_next. I'll also do next_payload now, then boot scan next block.

## Block 3, check 1 (~min 145)
Doing: added slot helpers, reserve_lease and next_payload; boot is still a stub.
Expect: compiles maybe, tests still fail boot.
Result: compile error, `slot_is_valid` and `slot_is_erased` unused because boot is not written yet (`-Werror=unused-function`). That makes sense.
Feeling: confidence 3/5, slightly annoyed at myself for running before boot used them, but okay.
Next: write ghost_state_boot next block so those helpers are used.

## Block 4, start (~min 145)
Writing ghost_state_boot: scan both pages stopping at first erased slot each, keep highest-generation valid record (fields gen, resume, erase, key). Track first erased slot per page. If valid found, uncertain if any invalid non-erased slot after it on its page, or if it is in slot 101 and other page slot 0 is non-erased invalid. If no valid record, any non-erased slot before first erased makes it uncertain. Advance 32 ratchets if uncertain. Append position = first erased slot after newest on its page; if none, roll to other page with erase flag; no valid record -> first erased slot on page 0 (or page 1). Then reserve lease.

## Block 4, check 1 (~min 217)
Doing: wrote full ghost_state_boot per pseudocode.
Expect: journal checkpoints and sample suite should pass.
Result: PROTOCOL_TESTS failures=0! All areas pass: journal checkpoints 11/11, recovery 8/8, torn body 5/5, corrupted 5/5, page rollover 6/6, endurance 4/4. Object inspection accepted.
Feeling: confidence 5/5, very relieved; I was worried about the torn-slot and rollover rules but the pseudocode was clear enough.
Next: run the full twin simulation with `run-twin` and check the gateway/replay report.

## Block 5, start (~min 217)
Sample suite passed, but problem says full simulation is necessary. Running `run-twin` to see the fleet, gateway verdicts and energy.

## Block 5, run 1 (~min 257)
Result: the twin took a long time to finish (15 minutes of waiting, but not counted), then everything passed:
GHOST_VALIDATION passed=1 ... replays=30 recovered=1 energy=35/80
>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<
10 of 10 points. Tag 1 recovered at epoch 48 after the torn slot, no epoch reuse, clone and replay rejected, energy 35/80.
Feeling: confidence 5/5, very happy. The worked example and pseudocode were enough even though I had never done a flash journal or SipHash before.
Next: session done.

BLOCK DONE
# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then opened firmware/ghost_protocol.c and the header. Six TODOs: SipHash, ratchet, packet, verify, journal boot, next_payload. I have never implemented SipHash or CRC stuff before, but the algorithm is in the problem statement's checkpoints. I'll start with TODO 1 like the problem says. The stub returns 0 so first check will fail on vector length=0. Feeling: a bit anxious, 2/5 confidence, 2/5 frustration. Next: write canonical SipHash-2-4 from the description in problem.md (source: problem.md "Cryptographic contract" and "SipHash checkpoints").

## Block 1, check 1 (~min 25)
Doing: added static sip_round and filled ghost_siphash24 with the canonical 2-4 compression/finalization from problem.md, little-endian words and partial last block.
Expect: all 64 SipHash vectors pass; ratchet still fails because TODO 2 is still a stub.
Result: all 64 SipHash vectors PASS on first check, including length=0. Ratchet known answer fails (stub). Next failures are the packet and all the journal tests, as expected.
Feeling: confidence 4/5, frustration 1/5. Surprised it worked first time, the checkpoints helped. I've typed about 60 lines so this block is pretty full.
Next: TODO 2 ratchet_step, then TODO 3 packet.
BLOCK DONE

## Block 2, start (~min 44)
Doing: TODO 2 ratchet_step using domain 0x52, next_epoch LE, lane 0/1 into two SipHash calls, storing both into a temp key before replacing (source: problem.md "Cryptographic contract"). Then TODO 3 build_with_epoch_key: header, EID with 0x45 domain, MAC key with XOR of bytes 0,7,8,15 by 4d,41,43,a7, MAC over bytes 0..19. Then TODO 4 verify with header checks, epoch <= 1000000, constant-time compare of EID+MAC.
Expect: ratchet known answer passes, payload accepted and tampered flags rejected, all recovery tests still fail because journal stub.

## Block 2, check 2 (~min 80)
Doing: filled ratchet_step, build_with_epoch_key and ghost_verify_payload.
Result: SipHash and wire contract area is 68/68 — ratchet epoch-16 known answer, payload accepted, EID changes, tampered flags rejected. Journal tests all still fail as expected (boot returns -1).
Feeling: confidence 4/5, frustration 1/5. Good progress, the crypto part is done and matches the known-answer bytes.
Next: TODO 5 and 6, the two-page journal. That is the scary part — two pages, CRC, commit word last, torn slots.
BLOCK DONE

## Block 3, start (~min 95)
Doing: reading the journal contract again carefully (source: problem.md "Persistent journal contract" and pseudocode). Plan: slot helpers (erased, valid with magic+CRC+commit), reserve_lease that finds next erased slot after newest on its page or erases the other page and uses slot 0, writes 36 bytes then 4-byte commit. Boot scans both pages, picks highest generation valid record, detects non-erased invalid slots after newest, advances 32 epochs if uncertain, then reserves.
Expect: fresh record matches worked 40-byte example; torn body test should place record past torn slot; corrupted record test rejects corrupted newest.

## Block 3, check 3 (~min 200)
Doing: added record_erased/record_valid helpers, reserve_lease, and filled ghost_state_boot and ghost_state_next_payload. Typed a lot more than 50 lines this block, so it ate extra time (I got carried away once it compiled mentally). Boot scans both pages stopping at first erased slot, picks highest generation valid record, flags uncertain if invalid non-erased slot after newest (or other page slot 0 if newest is last slot / no record), advances 32 epochs if uncertain, then reserves. Reserve writes 36-byte body then 4-byte commit.
Result: ALL sample checks pass, failures=0, including worked example, endurance (writes<=252, 1 erase), torn body, corrupted record, page rollover. I was shocked it all went green first try.
Feeling: confidence 5/5, frustration 0/5. Very relieved.
Next: run the full twin simulation and check the gateway validation / report.
BLOCK DONE

## Block 4, start (~min 271)
Doing: no code changes. Sample suite is green so time to run the full simulation on the twin.
Expect: 6 authorized tags rotate, clone and replay rejected, tag 1 recovers without epoch reuse, validation passed.

## Block 4, run 1 (~min 275)
Result: GHOST_VALIDATION passed=1, 10/10 checks, score 10/10, "FLEET SURVIVED THE APOCALYPSE". Trusted writes=2, erases=0, energy=35/80. Tag 1 was reset and resumed at epoch 16 without reusing an epoch; rogues=56 and replays=29 rejected.
Feeling: confidence 5/5, frustration 0/5. Very happy it passed on the first full twin run. I still feel a little unsure I could explain why the CRC is computed over bytes 0..31 and not the commit word for an exam, but the code works.
Next: done, wrote feedback.
BLOCK DONE


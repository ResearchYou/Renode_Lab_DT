# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem once (in English, slowly at the crypto part). SipHash and CRC are totally new for me. I opened ghost_protocol.c and the header, then ran `check` like the "Where to start" says. It shows 95 failures, first the SipHash vector length=0 expected 726fdb47dd0e0e31 got 0. The starter returns 0.
Plan: implement SipHash-2-4 first, section by section, then re-run check. I copied the rotate_left helper already in the file.

## Block 1, check 2 (~min 30)
Doing: wrote sip_round and ghost_siphash24 from the pseudocode in problem.md "SipHash checkpoints" (state constants, 2 rounds per block, last block length<<56, 4 final rounds).
Expect: all 64 SipHash vectors pass.
Result: `[PASS] SipHash-2-4 all 64 vectors match`! Failures dropped from 95 to 31. Remaining first is ratchet epoch-16 known answer.
Feeling: confidence 3/5, relief 4/5. It actually worked first try, but the rest (ratchet, journal) looks harder.
Next: implement ratchet_step (TODO 2) in the next block.

## Block 2, check 3 (~min 25)
Doing: implemented ratchet_step (two SipHash lanes with 0x52 domain byte, copy new key only after both), build_with_epoch_key (EID with 0x45 domain, MAC key XOR on bytes 0,7,8,15, MAC over 0..19), and ghost_verify_payload (header/epoch checks and constant-time compare of bytes 12..27 using the expected payload).
Expect: ratchet known answer and payload acceptance pass; tampered flags still rejected.
Result: all 68/68 in "SipHash and wire contract" pass! The remaining 28 failures are all journal TODOs 5-6.
Feeling: confidence 4/5, happy 4/5. The crypto part is done and I kind of understand SipHash now.
Next: ghost_state_boot and the journal records, carefully reading the worked example and pseudocode.
BLOCK DONE

## Block 3, start (~min 88)
Reading the journal contract again, the worked 40-byte record and the pseudocode. This has lots of details (resume epoch vs RAM epoch, torn slots, page rollover, erase count). I'll write helper functions for erased/valid slots, a reserve_lease function, then boot and next_payload. It is more than 50 lines, I know it will eat time, but I can't test boot without reserve.
Plan: implement journal scan + reserve + boot + next_payload all together, then run check.

## Block 3, check 4 (~min 30)
Doing: added journal helpers (erased check, magic/CRC/commit validation), reserve_lease (ratchet 16 steps, append 36-byte body then 4-byte commit, update generation/lease_end/journal_next, erase other page on rollover), ghost_state_boot (scan both pages to first erased slot, keep highest generation, detect uncertain torn slots after newest including slot 0 of other page when newest is in last slot, advance 32 epochs if uncertain, then reserve), and ghost_state_next_payload (reserve at lease_end, emit, advance epoch+key once).
Expect: all sample areas maybe pass; I was not sure about corrupted record but the older record stays valid and the invalid newer slot makes uncertain.
Result: ALL sample tests pass! PROTOCOL_TESTS failures=0. All 6 areas green (68/68, 8/8, 4/4, 5/5, 5/5, 6/6).
Feeling: confidence 4/5, surprised 5/5. I wrote a lot of code at once and it compiled with -Werror and passed, I was sure there was an off-by-one in the slot offsets.
Next: run the full twin simulation now that the sample suite passes, and check output/report.html.
BLOCK DONE

## Block 4, run 1 (~min 293)
Doing: no code changes, running `run-twin` for the first time on the full swarm (6 tags, gateways, clone and replay attacker, tag 1 reset).
Expect: native suite passes and gateway accepts fleet, rejects replay/clone, recovered=1, energy<=80.
Result: full twin passed! 10/10 checks, GHOST_VALIDATION passed=1 tags=6/6 rotated=6/6 valid=527 rogues=56 replays=29 recovered=1 energy=35/80. The replay attacker's old epoch-0 packet was rejected, clone rogue=56, tag 1 resumed at epoch 16 after the reset without reusing an epoch, and the energy stayed at 35/80.
Feeling: confidence 5/5, proud 5/5. I was honestly expecting at least one journal bug in the real Zephyr build. It is a bit tiring that the journal took so many lines/time, but seeing the fleet survive is great.
Next: done — the validation passed. Write feedback.
BLOCK DONE


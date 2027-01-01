# Journal of Ana Georgescu

## Block 1 (~min 0-40)
Read problem.md and the header/tests once. The contract is clear: the level-3 starter gives SipHash, ratchet, mac_key and record helpers, and leaves TODOs 3-6. Implemented build_with_epoch_key (domain 0x45 EID, masked MAC key over bytes 0..19), constant-time verify over EID+MAC with header/epoch checks, journal boot scan with generation selection, uncertain-slot 32-epoch skip and reservation, and next_payload with renewal at lease_end. Journal slot advance tracked in state.journal_next with a high-bit flag for "must erase other page next".
Typing: 160 lines in the block, so it billed 40 min; my own fault for dumping all four TODOs in one edit instead of splitting. Realism note: the fake-flash write semantics (1-to-0 only, 36-byte body + 4-byte commit) are faithful to nRF flash; the contract is stricter than real Zephyr NVS but fine for a lab.
Expected: sample suite passes; twin should show tags 2-6 and tag 1 after recovery; energy for tag 1 should be 75/80.
Result: check passed 0 failures. Twin run next.
Feeling: confidence 4/5, frustration 1/5 (only the typing-budget accounting annoyed me).
Next: run-twin, inspect report and tag flash dump.

## Block 1, run 1 (~min 40)
Result: twin passed 11/11 checks, energy=75/80, recovered=1, replays=28, rogues=57; tag 1 boot 2 at epoch 1728 after two-lease skip, end record page 1 slot 0 generation 99 resume 1744 erase_count 1. All observer gateways saw all 6 tags and rotations.
Feeling: confidence 5/5, frustration 1/5. The lab works and the contract is tight.
Mentor notes: the core difficulty for students will be the uncertain-slot rule at page end and the 36-byte body + separate 4-byte commit write; the fake flash's torn-body fill pattern (rest of slot set to byte index) is slightly artificial but good at catching slot reuse. The typing-budget billing at 2x pace (160 lines -> 40 min) is surprising when all four TODOs are done in one edit.
BLOCK DONE


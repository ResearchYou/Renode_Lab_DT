# Journal of Mihai Dumitrescu

## Block 1, start (~min 0)
Read problem.md twice and the starter header/source plus the sample tests. Plan: TODOs in order, use `check` for fast feedback before touching the twin. First failure is SipHash vector length=0, as expected.
Implemented SipHash-2-4 (key setup, little-endian 8-byte blocks, length-in-top-byte final block, 4 final rounds) and the two-lane ratchet using domain 0x52 + epoch_le32 + lane (source: problem.md "Cryptographic contract"). Checkpoints in problem.md "SipHash checkpoints" match the canonical algorithm.
Expect: all 64 SipHash vectors and the epoch-16 ratchet known answer pass.

## Block 1, after edit (~min 20)
Doing: implemented TODO 1 and TODO 2 (added sip_round, sip_compress, ghost_siphash24, ratchet_step).
Next: run `check` to verify.
Result: 64/64 SipHash vectors and the epoch-16 ratchet known answer pass. Confidence 4/5.
Doing: implemented TODO 3 (build_with_epoch_key: header, EID domain 0x45, MAC key XOR 0x4d/0x41/0x43/0xa7, MAC over bytes 0..19) and TODO 4 (company 16-bit check, version, epoch <= 1000000, constant-time loop over EID+MAC).
Expect: payload acceptance and EID rotation pass; boot/next still fail until TODO 5-6.
Result: 68/68 in "SipHash and wire contract" pass. Feeling: confidence 4/5, good momentum.
Next block: implement journal boot (TODO 5) and next_payload (TODO 6) carefully against the pseudocode.
BLOCK DONE

## Block 2, before check (~min 67)
Doing: implemented the journal per problem.md pseudocode: scan both pages stopping at first erased slot, keep highest generation valid record, flag uncertainty for invalid slots after newest (and slot 0 of the other page when newest is last slot), add 32 epochs on uncertainty, and reserve a lease (record bytes 0..35 then commit) with page rollover erase. Also implemented next_payload with reserve-at-lease-end and one ratchet step per emission.
Worry: torn-body boot must skip the torn slot and write the next record past it; I track journal_next as the first erased slot after the newest record, skipping non-erased invalid slots, with offset 4080/8176 marking a full page.
Expect: sample suite mostly or fully green.
Next: run `check`.
Result: first compile failed with -Werror=maybe-uninitialized on best_key; initialized it to {0} and re-ran. All sample tests pass (96/96), including torn body, corrupted record, rollover and 2000-epoch endurance. Feeling: confidence 5/5, relieved the pseudocode mapped cleanly.
Next: run the full twin to check the 28-byte wire packet against the gateway and the reboot/replay scenario.
Result: run-twin passed all 10 validation checks and 96/96 native sample tests, energy 35/80, recovered=1, replays rejected, rogues rejected. ">>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<". Feels great after ten years of Spring Boot to get a bare-metal protocol right on the first twin run. Confidence 5/5.
Feeling: code is clean and follows the pseudocode closely; the only hiccup was the maybe-uninitialized warning on best_key and the check command not accepting a path argument here (had to run `check` from the workspace root). Done early, well inside the 8-hour budget.
BLOCK DONE


# Journal of Ioana Popescu

## Block 1, run 1 (~min 12)
Read problem.md all the way through once, then ghost_protocol.c and the header. Level 3: SipHash and ratchet are given, I have to do TODO 3, 4, 5, 6. `check` did not work ("This lab has no quick check; use run-twin"), so I have to use the twin to test anything.
Doing: filled in build_with_epoch_key (EID with input 0x45 || epoch || sector, MAC key from mac_key, MAC over bytes 0..19) and ghost_verify_payload (check company ID bytes, version, flags 0 or 1, epoch <= 1000000; compare bytes 12..27 by OR-ing XORs).
Expect: packet known-answer and verify checks should pass; journal checks will still fail because boot/next are still TODO 5/6.
Feeling: confidence 3/5, a little anxious about the constant-time part and about not having `check`. The bit shifts for MASK I copied from the starter ratchet code.
Next: run-twin and read the first failure.

## Block 1, after run 1
Result: ALL 113 checks in "SipHash and wire contract" passed! The packet vector matched on the first try, and every tamper byte was rejected. The rest fails as expected because ghost_state_boot returns -1 (journal not implemented). Also noticed two torn-write checks already pass just because boot fails before writing.
Feeling: confidence 4/5, happy the crypto part worked; still nervous about the journal rules.
Next: implement ghost_state_boot and ghost_state_next_payload (TODO 5/6) with scan, uncertainty skip, and lease reserve.

## Block 2 (~min 34)
Doing: wrote the `reserve_lease` helper (compute next = epoch + 16 ratchet steps, encode record gen+1, write 36 bytes then commit 4 bytes, roll over by erasing other page when slot reaches 102) and `ghost_state_next_payload` (check args, reserve if epoch == lease_end, build payload, epoch++, ratchet once). Copied the record write pattern from problem pseudocode "write bytes 0..35, then commit word".
Expect: still fails host tests because ghost_state_boot still returns -1; next block I write the scan/recovery part.
Feeling: confidence 3/5. The rollover logic with `journal_next = base + 102*40` was confusing to think through; I checked it twice with 4080 = 102*40.
Next: implement ghost_state_boot scan, uncertainty check and call reserve_lease.

## Block 3 (~min 52)
Result: terrible! Last block was rejected: I typed 60 lines, over the 50-line allowance, and the firmware went back to the start of block 2. Of — I did not know edits were counted like that. My journal stayed, my code did not.
Doing: re-added only `reserve_lease`, both on one line inside the for loop to stay under the limit. Did not run the twin because boot still returns -1.
Expect: code compiles (marked reserve unused for now so -Werror does not complain); journal tests still fail until boot and next are written.
Feeling: confidence 2/5, frustration 4/5. I need to count every line now.
Next: put ghost_state_next_payload back (small) in block 4, then boot in block 5, staying well under 50 lines.

## Block 4 (~min 86)
Doing: re-added ghost_state_next_payload (same code as before, 16 lines). Did not run yet, boot is still the stub.
Expect: next block after boot it should reserve, emit and advance once.
Feeling: confidence 2/5, still annoyed about the rejected block but calmer after counting.
Next: write ghost_state_boot in block 5, under 35 lines.

## Block 5 (~min 112)
Doing: wrote the boot scan part only: declares raw/bad/first_erased/best and scans both pages slot by slot, stopping at first erased slot, keeping highest generation committed record, marking invalid slots. Left a temporary `return GHOST_ERR_CORRUPT;` so it still compiles; recovery and reserve go in next block to stay under 50 lines.
Expect: still fails (boot returns -2 now), did not run.
Feeling: confidence 2/5. Splitting is slow but I cannot afford another rejected block.
Next: replace the temporary return with uncertainty check, recovered state, 32-step skip, and reserve_lease call.

## Block 6, run 2 (~min 130)
Doing: replaced the temporary return: if have_best, check bad slots after best up to first erased, and slot0 of other page if best is last slot of its page; else scan bad on both pages. If uncertain advance epoch 32 ratchet steps and recovered=true. Then call reserve_lease. Copied the 32-step skip from problem pseudocode `advance epoch by 32 ratchet steps` and the table `R + 48`.
Expect: sample journal tests should mostly pass; maybe some torn/rollover edge fails.
Feeling: confidence 3/5, nervous before the run, hands crossed.
Next: run-twin and read failures.

## Block 6, after run 2
Result: ALL host suite areas passed 139/139! And the full Renode swarm also passed: 11/11 points, all 6 tags discovered and rotating, clone and replays rejected, power-cut recovery boot1 epoch 1680 -> boot2 1728, energy=75/80, clean reboot tag2 at 3504, and `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`.
Feeling: confidence 5/5, huge relief. The split into small blocks was worth it after the rejected block.
Next: session passed, write feedback.json when asked.

BLOCK DONE


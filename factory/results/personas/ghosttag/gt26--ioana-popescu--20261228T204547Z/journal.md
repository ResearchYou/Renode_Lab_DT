# Journal of Ioana Popescu

## Block 1, check 1 (~min 4)
Doing: read problem.md and ghost_protocol.c, ran check first like the instructions say (source: problem.md "Where to start"). Then filled in TODO 3 and TODO 4: EID uses domain 0x45 and epoch||sector, MAC key comes from mac_key and signs bytes 0..19, verify checks company ID/version/flags/epoch and compares 16 bytes with an accumulated XOR so it has no early return.
Expect: the whole "SipHash and wire contract" area passes; journal still fails because boot/next_payload are stubs.
Result: 70/70 in SipHash and wire contract, including the exact worked packet. Journal tests still fail as expected. I typed 30 lines, so the block cost 24 minutes already.
Feeling: confidence 3/5, frustration 1/5. The crypto part was mostly copying the contract, but the journal pseudocode has many cases (torn, uncertain, rollover) and I need to be careful with the 50-line block limit.
Next: implement ghost_state_boot scanning/uncertainty and the lease reserve helper in the next block.
BLOCK DONE

## Block 2, check 2 (~min 32)
Doing: wrote the lease-writing helper (reserve_lease) with body write then separate commit write, page rollover/erase flag, and implemented ghost_state_next_payload to reserve when epoch == lease_end, emit, then advance epoch and ratchet once. I kept ghost_state_boot as the stub for now so it still fails, but the code compiles cleanly.
Expect: no change in test results yet because every journal test needs boot, but compile succeeds and the helper is ready.
Result: compiled, inspected, same 39 failures as expected. I typed 40 lines this block, so the block cost 32 minutes.
Feeling: confidence 3/5, frustration 2/5. The numbered journal rules are clear in the table but there are many corner cases and writing compactly to fit the line budget is annoying. I am a bit worried about being over the pace again.
Next: implement ghost_state_boot's scan, recovery, uncertainty check and call reserve_lease.
BLOCK DONE

## Block 3, check 3 and run 1 (~min 90)
Doing: implemented ghost_state_boot: scan both pages until erased slots, decode committed records, keep highest generation, detect invalid slots after the newest record (and slot 0 of the other page when newest is slot 101), recover cleanly or skip 32 epochs when uncertain, and reserve a lease.
Expect: all sample journal checkpoints pass, then the twin shows the recovered tag 1 and budget.
Result: check passed all 115 checks. The twin run passed 11/11, GHOST_VALIDATION passed=1, energy=75/80, no epoch reuse, clone and replays rejected. I did not even need a hint or a second twin run.
Feeling: confidence 5/5, relief 5/5. I was worried about the uncertain-slot rules but writing them carefully from the table worked the first time.
Next: session finished successfully; I can answer the exam questions about lease skipping and the commit write.
BLOCK DONE


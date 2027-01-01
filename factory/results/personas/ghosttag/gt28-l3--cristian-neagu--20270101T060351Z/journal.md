# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the problem and starter. Level 3 means TODOs 3-6. Payload and journal pseudocode are all there (source: problem.md), so I'm just filling them in and running check before burning a twin run.
Wrote build_with_epoch_key (EID domain 0x45, MAC via mac_key), verify with XOR-diff loop, and the journal scan/reserve logic.
Expect: wire vector passes, maybe journal edge cases bite.
Result: typed too much (195 lines) and check refused to start; reverted the journal part to fit the block budget. Then compile error: `payload[4] > 1000000` is always false since byte is 0..255 — should read u32 (source: compiler error). Fixed, check ran: all 70 wire/crypto checks green. Journal all red only because boot/next are still stubs (I reverted them).
Feeling: confidence 4/5, frustration 2/5. Wire done; journal code was already written once but I deleted it to fit the line budget. Annoying but whatever.
Next: write the journal part in smaller pieces, two blocks if needed.

## Block 2, check (~min 20-40)
Doing: added append_record, reserve_lease, and ghost_state_boot scan/recovery. Compressed formatting to stay under 100 typed lines (was over at 114, then 105, now exactly 100).
Result: boot logic all green — fresh record matches worked vector, torn body skipped, checkpoints 1-3 pass. Only failures are where ghost_state_next_payload is still a stub returning -1.
Feeling: confidence 4/5, frustration 3/5. The line budget is honestly more annoying than the protocol; I typed the same journal code twice.
Next: implement next_payload (reserve at lease end, emit, advance once) and run check.

## Block 3, run 1 (~min 60)
Doing: filled in ghost_state_next_payload: reserve at epoch==lease_end, build payload, epoch++, ratchet one step.
Result: check all green, 0 failures across every area. Now running the twin to see the real swarm and tag 1 power cut.
Expect: hopefully fleet survives; watch energy on tag 1 (budget 80).
Result: 11/11 checks passed, GHOST_VALIDATION passed=1, energy=75/80, recovered=1, replays=28 refused, rogues=56 refused. Full fleet survived on run 1.
Feeling: confidence 5/5, frustration 1/5. First twin run and done — leaderboard points secured, back to pizza.
BLOCK DONE
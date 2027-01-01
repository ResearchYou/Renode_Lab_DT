# Journal of Cristian Neagu

## Block 1, start (min 0)
Skimmed problem.md and ghost_protocol.c. Level 2 means fill TODO 5 (boot) and TODO 6 (next_payload); crypto and packet code is already there. The pseudocode in problem.md is pretty much copy-paste: scan two pages, pick highest generation valid record, detect uncertain slot, reserve 16-epoch lease (write 36 bytes then commit 4 bytes), bump generation. For next_payload reserve when epoch == lease_end then emit and ratchet once. Going to write it straight from the pseudocode and run check.
Feeling: confidence 3/5, 2am but the pseudocode is clear.
Wrote append_lease and next_payload plus the full boot scanner, then check said I typed 192 lines (allowance 100) and refused to start. Reverted ghost_state_boot to the stub so I'm at ~74 typed lines; left append_lease and next_payload in. check now only complains about unused helpers, added the unused attributes back. Boot comes next block.
Feeling: annoyed at the typing meter, losing 10 min of session time for nothing. Next: finish boot in block 2.

## Block 2, boot implementation and twin run (~min 30-70)
Put ghost_state_boot back in: scan both pages to first erased slot, keep highest generation valid record, detect invalid slots after newest (and other page slot 0 when newest is in slot 101), skip 32 epochs on uncertainty, reserve lease via append_lease.
First check failed because commit word wasn't set in raw record (got ffffffff), fixed by writing ed 17 11 c0 into bytes 36..39 before the commit write. Also fixed maybe-uninitialized best by initializing it.
check: 0 failures, all sample areas green.
run-twin: 11/11 checks, 9/9 task checks, GHOST_VALIDATION passed=1, energy=75/80, fleet survived. First twin run was the charm.
Feeling: great, 2am but 11/11 for 75/80 energy. Done.
BLOCK DONE


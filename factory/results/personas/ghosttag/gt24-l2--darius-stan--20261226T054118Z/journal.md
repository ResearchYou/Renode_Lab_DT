# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md for the examples. Saw the 28-byte packet example and the 40-byte record example, and the lease table looks like a state machine I can translate almost directly. C is weird but the starter already has SipHash, ratchet, build, verify, crc32, encode/decode. So I only have to fill ghost_state_boot and ghost_state_next_payload.
Plan: write the journal scan/recover/lease logic into ghost_protocol.c, then run check and see what breaks.
Feeling: confidence 3/5, tired 3/5. The pointer stuff in the struct is a bit scary but the helper functions do the byte reading/writing already.

## Block 1, before run 1 (~min 8)
Doing: wrote boot (scan both pages, reject bad magic/CRC/commit, skip two leases if uncertain, reserve lease) and next_payload (reserve at lease_end, build packet, ratchet). Tried `check` but lab says use run-twin.
Expect: maybe compiles and gets some journal checks green, or a compiler error.
Result: harness said 209 typed lines is over the 40-line allowance for one block, so run-twin refused to start. Had to revert my whole change. Annoying, the block is basically gone.
Feeling: confidence 2/5, frustration 4/5. Now I know: type small chunks per block.
Next block: add the lease writer first, keep under 40 lines.

## Block 2 (~min 53)
Doing: added the reserve_lease helper (ratchet 16 steps, encode record, write 36 bytes, then commit word, erase other page on rollover). Kept it to 33 lines so the tool doesn't complain again. Haven't run the twin yet because boot/next still return -1.
Feeling: confidence 2/5, tired 4/5. Writing C one line per minute feels slow.
## Block 3 (~min 73)
Doing: wrote ghost_state_next_payload (reserve at lease_end, emit, epoch++, ratchet) and a ratchet_advance helper. Still need boot.
Feeling: confidence 2/5. The lease_end/epoch bookkeeping looks right on paper but I have not seen the twin yet.
## Block 4 (~min 113)
Doing: wrote the boot scan (both pages until first erased slot, keep highest generation) and the uncertain-slot checks (torn slot after newest, or slot 0 of other page when newest is last). Still need state restore, skip-32, choose next journal slot, reserve.
Feeling: confidence 2/5, frustration 3/5. I hit exactly 40 lines so the block cost 40 minutes. Need to be more compact.
## Block 5, before run 1 (~min 138)
Doing: finished boot tail (restore record, skip 32 epochs if uncertain, pick next slot, reserve lease). First compile/run attempt.
Expect: compiler errors or some journal checks fail.
Result: it built first try and every suite check passed! 113/113 wire, all journal/torn/corruption/rollover/endurance green, and the swarm passed 11/11 with energy=75/80. Flash matches expected, recovery boot1 epoch 1680, boot2 1728. Very surprising for my first C program.
Feeling: confidence 5/5, tired 4/5. Cool sim tho, the output was huge but the report at the end was clear.
BLOCK DONE
# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 12)
Read the starter first (main.c, stm32f4.h, token_protocol.h), then skimmed problem.md. The replay logic in RAM is already there; the two TODO functions are `persist_state` and `restore_state` and the flash driver is handed over, so this is an EEPROM-emulation exercise, nothing exotic. No HAL names needed, just the given driver.
Plan: append-only log of full snapshots in sector 1 (magic "YKT4", window, counter, replay_count, replay_next, 8 ring entries packed as 9 words, CRC32 over the body written last). On boot scan all slots, last valid one wins, then erase and write the restored state back as slot 0 (compaction). When the sector is full, erase and restart at slot 0.
Expect: boot restores counter=4 with the 4 stored pairs, request 7 accepted, 8 and 9 replays, counters continue from 4.
Changed ~180 lines. Let's run.

## Block 1, run 2 (~min 15)
Result: build tripped on my side first (forgot <stddef.h> for NULL, and a w++ inside the crc call), fixed both in a minute. Second run boots, "TOKEN: flash restore counter=4 records=4", request 7 ACCEPTED at counter=5, 8/9 REPLAY, everything green: functional 16/16, replay 6/6, precedence 2/2, POWER_CUT pass.
Feeling: confidence 5/5, frustration 1/5. Straightforward once the driver is given. Those Renode "Unhandled write ... PG/PSIZE" warnings are noisy as hell — the problem.md said they're harmless, so ignored them, but an IDE terminal spamming that is bad UX.
Observations: I write full snapshots every AUTH (83 words, ~20 records per sector, then erase). Satisfies "plan for the sector filling up". Not the most wear-friendly; an A/B pair of sectors or append-only deltas would be what I'd do in production. Also the compaction on boot costs one erase + one write; fine on Renode.
BLOCK DONE


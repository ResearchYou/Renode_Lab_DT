# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem once. It says write persist_state and restore_state. I am a bit nervous about flash but the helpers do everything: record_from_state, record_is_blank, record_valid, record_write, flash_erase_sector1. O idee: keep appending records in free slots, and erase only when the sector is full. I also noted that on first boot the sector reads 0x00000000, so nothing looks blank; my loop will find no blank slot, erase, and write slot 0.

Doing: implemented persist_state: fill rec, scan for first blank slot, erase+slot 0 if full, write record, print if write fails (source: problem.md "The record helpers").
Expect: STATE_IN_FLASH green after the run, restore not done yet so the post-cut requests may still fail.
Feeling: confidence 3/5, anxiety 3/5.
Next: run-twin and read the report.

## Block 1, run 1 (~min 5)
Result: STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR are green! The post-cut requests fail because restore_state is still empty, so counter restarts at 1 and the ring is empty. 26/32.
Feeling: confidence 4/5, relief. The flash part works exactly as I expected.
Next: implement restore_state by scanning all slots for valid records and keeping the one with the highest counter.

BLOCK DONE

## Block 2, start (~min 20)
Doing: wrote restore_state. Loop over all 53 slots: if blank remember that; if valid read it and keep the record with the highest counter (source: problem.md "The task": newest is highest counter; hint from report said look at restore_state). If a valid record exists, record_to_state(&best). If none and there are no blank slots (first boot reads all zero), erase sector 1 so persist_state can write slot 0 (source: problem.md "Two facts").
Expect: all 28 requests green, STATE_IN_FLASH/FLASH_PROGRAM/FLASH_WEAR still green.
Feeling: confidence 4/5, a bit worried about the first-boot erase count but it was already 1 before and within 2.
Next: run-twin.

## Block 2, run 2 (~min 24)
Result: 32/32, ALL TOKEN SECURITY CHECKS PASSED! The restored counter continues (5 after the first cut, 13 after the second), replays are caught, RING_ORDER and STALE work, flash checks all green with 1,0,0 erases.
Feeling: confidence 5/5, very happy and relieved. The append-only slot idea was simpler than I feared. Still a bit unsure about exam details like ring order and CRC, but the code is mostly given helpers.
Next: finish. No more changes needed.

BLOCK DONE
# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom once, then looked at main.c. The two functions persist_state and restore_state are empty. I'll start with persist_state like the task says: make a record with record_from_state, find a blank slot, and write it with record_write. On the first boot the sector reads 0x00000000 so probably no slot is blank (the problem warned me about this), so if I don't find a blank slot I erase sector 1 first and use slot 0. I copied the error-check style from the helpers. I'm nervous about the erase wear limit but it says at most 2 erases per power-up and here I'd erase at most once per persist call if the sector is full.

## Block 1, before run 1 (~min 10)
Doing: wrote persist_state in firmware/main.c. It builds a record, scans slots for a blank one, erases sector 1 if none, then writes. Expect: STATE_IN_FLASH goes green; restore_state is still empty so the requests after the power cuts will probably still fail. Feeling: confidence 2/5, anxiety 3/5.

## Block 1, after run 1 (~min 15)
Result: STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR are green (erases 1, 0, 0). The six failures are all after the two power cuts: the counter restarts at 1 because restore_state is still empty. The report hints point at restore_state.
Feeling: confidence 3/5, less anxious, it's clear what is missing. Next: write restore_state to find the newest valid record (highest counter), load it with record_to_state, and erase/compact the sector at boot.

BLOCK DONE

## Block 2, before run 2 (~min 28)
Doing: wrote restore_state. It scans all 53 slots with record_valid, keeps the valid record with the highest counter using record_read and struct assignment, then copies it to the state with record_to_state. Then it erases sector 1 and writes the newest record back into slot 0 (compaction at boot, so the sector always starts fresh with lots of blank slots). If there is no valid record it just erases so the first persist sees blank slots. I used the same error prints as persist_state. Expect: the requests after both power cuts now see the restored counter and ring, so all 32 checks green. Feeling: confidence 3/5, worried about flash wear or programming the same slot twice.

## Block 2, after run 2 (~min 36)
Result: ALL 32 CHECKS PASSED! STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR all green (erases 1, 1, 1 per power-up, so my boot erases are within the limit of 2). The power-cut requests now get the right counters and replay answers, including RING_ORDER. The build also had no warnings this time because record_valid, record_read and record_to_state are used.
Feeling: confidence 5/5, relieved and a bit proud. I understand now why the newest record is chosen by the highest counter and why I need to erase and rewrite at boot so the sector does not fill up. Next: write feedback.json if the harness asks for it.

BLOCK DONE
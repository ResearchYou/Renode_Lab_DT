# Journal of Andrei Ionescu

## Block 1, run 1 (~min 8)
Doing: read the starter code first, then the problem. The level 3 code hardcodes sector 1 and always erases sector 1 at boot and when full, so a cut during that erase kills the only copy. I changed persist_state to scan the active sector for a blank slot, and when it is full toggle to the other sector, erase that other sector, and write slot 0 there. restore_state now scans all 106 slots across both sectors, restores the highest counter and remembers which sector it came from, and does not erase anything (source: problem.md "The task" and "What a power cut leaves in the flash"). This is the classic double-buffer / ping-pong flash scheme from STM32 EEPROM emulation.
Expect: all cuts survive because the sector holding the newest record is never erased; the other sector is only erased when the active one is full.
Result: running now.
Feeling: confidence 4/5, frustration 1/5. Straightforward if the simulator follows the stated flash model.
Next: run-twin and check the three CUT/ALWAYS_A_COPY checks.

## Block 1, run 1 result (~min 12)
Result: 16/16 on the first run. All CUT checks, ALWAYS_A_COPY, FLASH_PROGRAM and FLASH_WEAR are green; task progress 3/3 beyond starter. No compiler warnings. The double-sector ping-pong with active_sector restored from the newest record did it.
Feeling: confidence 5/5, frustration 1/5. Done before the block was half over. I beat the 15-line reference with about 11 typed lines.
Next: write feedback.

BLOCK DONE


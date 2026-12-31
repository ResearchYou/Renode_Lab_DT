# Journal of Andrei Ionescu

## Block 1 (~min 5)
Skimmed the starter (read main.c first, then problem.md). Persist/restore are the only TODOs. I wrote both at once:
persist finds a blank slot, erases sector 1 and reuses slot 0 if none; restore scans all slots for valid records and
keeps the highest counter, else resets to empty state. I know from the problem that the first boot has 0x00000000
(not blank), so persist will take the erase path once. Expect STATE_IN_FLASH and the post-power-cut requests to pass.

## Block 1, run 1 (~min 12)
Result: 32/32, all green on the first run. Erases per power-up were 1, 0, 0 (only the initial 0x00000000
sector needed the erase; the other boots had blank slots). Restore picked counter 4 and then counter 13
across the two power cuts. Feeling: confidence 5/5, no hints needed, though the toolchain/Renode wasn't
STM32CubeIDE. Next: done, writing feedback.
BLOCK DONE


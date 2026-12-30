# Journal of Andrei Ionescu

## Block 1, pre-run (~min 8)
Skimmed main.c first, then problem.md. The two TODOs are pretty standard flash logging:
persist builds a record, uses the first blank slot, erases sector 1 only if no slot is
blank (fresh simulator sector reads 0x00000000, so first boot hits that path). restore
scans all 53 slots, keeps the valid record with the highest counter (source: problem.md
"The task" / restore_state comment), loads it, otherwise zeroes state.
Expect: STATE_IN_FLASH green, replay/counter checks across both cuts green.
Feeling: confident 4/5, this is like an EEPROM wear-levelling log, not rocket science.
Next: run-twin.

## Block 1, run 1 (~min 10)
Result: 32/32 PASS on the first try. STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR
all green (erases per power-up 1, 0, 0).
Feeling: confidence 5/5. Honestly the level is well scaffolded: the record helpers hide
all the flash register work, so it is just a log append + max-counter scan. A bit too
easy for a "level 3" if you have done flash wear-levelling before, but fine.
Next: nothing left; all checks pass. I'd wrap up and show this to the team lead.

BLOCK DONE


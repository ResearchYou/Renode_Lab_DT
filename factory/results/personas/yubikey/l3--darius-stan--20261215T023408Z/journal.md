# Journal of Darius Stan

## Block 1, start (~min 0)
Doing: read problem.md (looked at the table and the level 3 bit, skimmed the rest), main.c, stm32f4.h, run_test.resc. There are four TODO functions: flash_erase_sector1, flash_program_word, persist_state, restore_state. Main already calls persist_state() after accept and restore_state() at boot. Power cut is after request 6, so the counter (4) and the ring (4 pairs) must be in flash at 0x08004000.
Plan: write one record per save: magic, counter, count, next, 8*(nonce + 32-byte challenge), then a checksum. Erase sector at boot (unconditionally, it reads 0 not 0xFF), then each persist just appends the next record after the last valid one. On boot scan the sector and pick the last valid record (checksum ok + magic). Counter goes up, so the last one is the newest. Also print something at boot so I can see in the log if restore found anything.
Guess: flash gets unlocked with the two keys, erase with SER + SNB=1 + PSIZE x32 + STRT, program one word with PG, write word, wait for BSY, clear PG, read back and compare.

## Block 1, run 1 (~min 15)
Doing: filled in the four functions in main.c (record = magic, counter, count, next, 8 pairs, checksum; erase sector in restore_state, append record per accepted AUTH up to 70 slots, then erase again). Added a uart print on save/restore so I can see what happened.
Expect: checks 1-6 fit without flash, then power cut at 6, reboot prints restored records=4 counter=4, and rest passes if flash works. Worst case 6/24 if flash is broken.
Feeling: confidence 3/5, the flash register stuff is guesswork but it matches the header names.
Result: run-twin refused the run, saying I changed 148 lines this block which is ~148 minutes and the 60 min are used up. My code is in main.c but it was never compiled or run. Need to check it compiles next time, maybe the flash helper names or the TOKEN_MAX_RECORDS macro in stm32f4.h (it uses REC_SIZE which is defined later in main.c, so it only works if used after the #define... restore_state uses it after REC_SIZE so should be ok).
Blunt note: putting all the flash code in one block was too much typing, should have written less.
BLOCK DONE
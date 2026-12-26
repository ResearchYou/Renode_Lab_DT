# Journal of Ana Georgescu

## Block 1, pre-run (~min 6)
Read problem.md fully once. Starter is a level 3 append log that only uses sector 1 and rewrites after erasing. Obvious failures: erasing sector 1 with the only copy, and restore erasing/rewriting at boot. Real flash behaviour: programming can tear a word, erase can tear a sector; two sectors let me keep the newest valid record in the old sector while the other is erased/written.

Changed `persist_state`/`restore_state`:
- append to the active sector (the one holding the highest-counter valid record) at the next blank slot; torn slots are non-blank and get skipped;
- when active sector is full, erase the *other* sector and start at slot 0 there; the old sector still holds the newest record through the erase and the new write;
- `restore_state` only scans and reads (no erase/write at boot), selects highest counter, resets state explicitly if none;
- first boot: sectors read 0x00000000 so I treat no-valid case specially: only erase sector 1 if no genuine blank/erased tail exists (first erase allowed), else continue after a torn first write.
Expect: likely all 16 checks if recovery after interrupted erase/erase+write cuts works. Concern: FLASH_WEAR rules on repeated erases and whether interrupted-erase detection is enough.

## Block 1, after run 1 (~min 10)
Result: 16/16 PASS on first attempt. UART shows cuts, boots and retried AUTHs; counters survive to 118, final 8 replays refused, no FLASH_WRITE issues except expected torn writes on cut boots. Report green on all CUT_, ALWAYS_A_COPY, FLASH_PROGRAM, FLASH_WEAR.
Feeling: confidence 5/5, frustration 1/5. Straightforward once you see the two-sector ping-pong and stop tidying at boot.
Mentor notes: starter's level-3 `restore_state` rewriting at boot is the trap; first-boot 0x00000000 sectors are the non-obvious bit (in real NOR it would be 0xFF and my empty-tail check would behave differently, though still workable). `record_is_blank` only checking word 0 is a deliberate trap for interrupted erase (first 1 KiB blank, rest damaged). Students will likely miss torn-slot skipping or erase the only valid sector.
BLOCK DONE
# Journal of Andrei Ionescu

## Block 1, pre-run 1 (~min 5)
Read the starter main.c and the headers first, then skimmed problem.md. Two TODO functions, the flash driver and record helpers are all there, so this looks like straightforward bookkeeping, not rocket science.
Wrote persist_state (find first blank slot, erase if none, record_write) and restore_state (scan valid slots for highest counter, then erase and compact the winner into slot 0; erase on empty sector because the simulator reads 0x00000000 on a fresh sector).
Expect: all 9 extra checks green on the first run. If not, probably FLASH_WEAR or something about erase counts.
Result: 32/32, all 9 task checks green on the very first run, 1 erase per power-up. Compilation was clean with no warnings. Total time maybe 2-4 min for the simulator.
Feeling: confidence 5/5, satisfaction 4/5. Honestly the lab is well set up; the only friction is that first-boot sector reads 0x00000000 instead of 0xFFFFFFFF, which is a simulator quirk, not real STM32 flash. In industry you would never design a token without A/B slots or a journal so a power cut between erase and write cannot brick you, and the "never cuts power there" rule is a lab crutch. Also, the helper functions hide FLASH_SR error clearing, but it works here. Not a fan of Renode's slow startup, but the report output is clear.
Next: done, probably nothing left except maybe look at the discussion questions.

BLOCK DONE


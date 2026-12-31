# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem statement once. It is about losing token state if the power fails during flash writes/erases. There are two flash sectors for records, slots 0..52 in sector 1 and 53..105 in sector 2. The starter `persist_state` only uses sector 1 and erases it when full, which is what loses the only copy. `restore_state` also erases sector 1 at boot, which seems dangerous.
The problem says the untouched firmware passes 13 of 16 checks and tells me to run it once first.
Doing: run untouched starter to see the baseline report.
Expect: 13/16, three red checks about power cuts/always a copy.

## Block 1, run 1 (~min 4)
Result: 13/16 as the statement said. Red: CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY. I saw "FLASH WRITE FAILED" a lot and the counter restarted from 1 after cuts.
Doing: changed `persist_state` to write to the first blank slot in the current sector; only when that sector is full, erase the OTHER sector and switch to it (so the old record stays valid during the erase). Changed `restore_state` to scan both sectors, pick the valid record with the highest counter, and not erase or write at boot. Added `active_sector` to remember which sector is current.
Expect: all 16 green, including power cut during erase and twice.
Feeling: confidence 3/5, nervous about the very first boot when both sectors read 0x00000000 and no slot looks blank.

## Block 1, run 2 (~min 9)
Result: ALL 16 CHECKS PASSED! The three red checks (CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY) went green, and no check broke. I was worried the first-boot zeros would make FLASH_WEAR fail, but the checker accepted erasing the other full-looking sector and writing there.
Feeling: confidence 5/5, very relieved. The "FLASH WRITE FAILED" messages in UART are just the cuts; the token recovered every time and the counter kept going up.
Next: done, wrote feedback. What I understood: keep the newest complete record in one sector, append next to it, and only erase the other sector when the active one is full, so there is always a valid copy during erase. At boot just scan both sectors for the highest valid counter and do not erase or write anything.

BLOCK DONE
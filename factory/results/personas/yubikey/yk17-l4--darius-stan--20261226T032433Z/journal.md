# Journal of Darius Stan

## Block 1, run 1 (~min 0)
Skimmed the problem. Lots of text, mostly about flash sectors and power cuts. The worked example makes some sense: torn record is ignored, newest valid record wins. The starter is "level 3", 13/16 checks pass. No idea what persist_state/restore_state should do yet, but let's just hit Run and see the verdict like a judge.
Expect: 13/16 green.
Result: 13/16, same as promised. Fails: CUT_TWICE (counter 16 lost on second write right after boot), CUT_IN_ERASE (counter 44 lost during erase), ALWAYS_A_COPY (sector 1 erased while it had the only counter 12). Lots of "FLASH WRITE FAILED" and reboot-to-counter-1 in UART. So the starter plugs along until it hits the end of sector 1, erases it, and loses everything if power cuts during erase or if boot erases the only copy.
Feeling: confidence 2/5, frustration 2/5. Tired already, C code looks alien, but the verdict is clear enough.
Next: use hints about erase/boot.

## Block 1, run 2 (~min 5)
Hints 3, 4, 5 (source: hint 3/4/5): don't erase at boot, just read; use both sectors; when the current sector is full, erase the OTHER sector and write there; remember cur_sector from wherever the newest counter is among all 106 slots.
Changed persist_state to only write into blank slots of cur_sector, and when full switch sector, erase it, write there. restore_state scans RECORD_SLOTS and records the sector of the newest. (I still don't fully get "sector never erased reads 0", but if cur_sector starts at 0 and sector 1 has no blank slots, it erases sector 2, so maybe it works.)
Expect: CUT_IN_ERASE and ALWAYS_A_COPY green, hopefully CUT_TWICE too since boot no longer erases.
Feeling: confidence 3/5, frustration 2/5. C is weird but the changes are small.
Result: 16/16, all green! Same failures fixed, nothing broken. log said last answer 161 ms, fine.
Feeling: confidence 5/5, relief 4/5. Honestly surprised it worked second try. The formula with cur_sector and erasing the other sector was the whole trick; hints 3 and 4 basically gave it away. Without them I'd probably still be erasing at boot.
Next: done, team gets the points.
BLOCK DONE
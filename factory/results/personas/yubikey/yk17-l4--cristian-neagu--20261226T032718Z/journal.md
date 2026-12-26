# Journal

## Block 1, pre-run (~min 0)
Skimmed the problem (2 a.m., not rereading it). It's a flash persistence bug: level 3 keeps everything in sector 1 and erases sector 1 while it may hold the only record. There are two sectors. Obvious hack: alternate/write to blank slots across both sectors and pick newest valid at boot. Not sure about the first-boot "sector reads 0x00000000" trap yet. Let me run the starter once to see the red checks.

## Block 1, after run 1 (~min 3)
Result: 13/16 as advertised. Red: CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY. Report hint says boot rewrites the only record and erase hits the sector with the only copy.
Plan: stop erasing/rewriting at boot (just pick highest valid across both sectors), persist writes to first blank slot in the newest record's sector, and only erases the other sector when current one has no blank slots. First boot all-zero chip: no valid record, no blank slot -> erase sector 1 once, write slot 0. Expect all 16 green.
Fix written in main.c (about 55 lines changed). Running again.

## Block 1, after run 2 (~min 8)
Result: 16/16, all green. CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY fixed, nothing broken. Only 26 typed lines, two runs total.
Feeling: confidence 5/5, not frustrated at all. The loop was fast enough (a couple minutes per run).
Next: done, collect my points.

BLOCK DONE
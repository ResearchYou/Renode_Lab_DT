# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the starter and problem. Level 3 keeps everything in sector 1 and erases sector 1 at boot and when full, so it can wipe the only copy. I'll alternate two sectors: fill the active one, only erase the other when active is full, and at boot keep the sector with the newest valid record. Also re-erase a sector that looks blank but is only half erased (first word blank, rest damaged). Wrote helpers sector_all_blank and active_sector tracking. ~45 typed lines.
Expect: all 16 green, or at least the erase-cut checks.
Feeling: confidence 4/5, energy 4/5.
Next: run-twin.

## Block 1, after run 1 (~min 5)
Run 1: 12/16. CUT_IN_ERASE, ALWAYS_A_COPY, FLASH_PROGRAM, FLASH_WEAR red, and FLASH WRITE FAILED a lot in the UART. Spotted my bug: sectors are numbered 1 and 2 but slot 53 is already sector 2; I multiplied active_sector by SECTOR_SLOTS instead of (active_sector - 1). So sector 2 writes went to slot 106+ and initial active=1 started in sector 2. Fixed base offsets for persist and restore.
Expect: write failures gone, wear/copy/erase cuts green.
Feeling: confidence 4/5, annoyance 2/5 (silly off-by-one).
Next: run-twin again.

## Block 1, after run 2 (~min 9)
Run 2: 16/16, all green. Fixed slot-sector indexing and it just passed. Whole thing took about 9 minutes of session time, 2 runs, 0 hints.
Feeling: confidence 5/5, happy, tired but satisfied. The feedback loop is fast when the report names the failing check; the off-by-one was mine. Hint text about "blank slots left" in FLASH_WEAR was actually what pointed me at the sector index bug.
BLOCK DONE

